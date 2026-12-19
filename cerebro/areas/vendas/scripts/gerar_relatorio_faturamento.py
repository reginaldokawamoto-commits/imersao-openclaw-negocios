#!/usr/bin/env python3
"""Gera visões de recebimentos a partir do livro de lançamentos.

Regra financeira: valores com status ``Pago`` ou ``Pagamento parcial`` entram
no mês da data do recebimento. O status parcial somente informa que resta saldo
do mesmo acordo; não posterga nem exclui o valor já efetivamente recebido.
"""

import argparse
import csv
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[3]
LANCAMENTOS = ROOT / "areas/vendas/financeiro/lancamentos.csv"
TZ = ZoneInfo("America/Sao_Paulo")
RECEIPT_STATUSES = {"pago", "pagamento parcial"}
TEAM_MEMBERS = ("Paola", "Tamires")


def production_bucket(category: str) -> str:
    """Normaliza categorias financeiras para a visão comercial da equipe."""
    value = (category or "").strip().lower()
    if "bloqueio" in value:
        return "Bloqueios"
    if "procedimento" in value:
        return "Procedimentos"
    if "acompanhamento" in value or "programa" in value:
        return "Programas"
    if "consulta" in value:
        return "Consultas"
    return "Outros"


def team_production(paid):
    """Retorna quantidade e valor recebido por responsável comercial."""
    production = {
        member: defaultdict(lambda: [0, Decimal()]) for member in TEAM_MEMBERS
    }
    for _, amount, row in paid:
        responsible = (row.get("responsavel") or "").strip().lower()
        member = next((name for name in TEAM_MEMBERS if name.lower() in responsible), None)
        if member:
            bucket = production_bucket(row.get("categoria") or "")
            production[member][bucket][0] += 1
            production[member][bucket][1] += amount
    return production


def money(value: Decimal) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def read_rows():
    rows = []
    with LANCAMENTOS.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                row_date = date.fromisoformat(row["data_lancamento"])
                amount = Decimal(row["valor_bruto"])
            except (KeyError, ValueError, InvalidOperation):
                continue
            rows.append((row_date, amount, row))
    return rows


def summarize(rows, start, end):
    selected = [(d, amount, row) for d, amount, row in rows if start <= d <= end]
    # Cada linha representa um recebimento efetivo. "Pagamento parcial" não
    # significa ausência de receita: só indica que ainda existe saldo em aberto.
    paid = [
        (d, amount, row)
        for d, amount, row in selected
        if row.get("status_pagamento", "").strip().lower() in RECEIPT_STATUSES
    ]
    totals_by_category = defaultdict(Decimal)
    totals_by_method = defaultdict(Decimal)
    for _, amount, row in paid:
        totals_by_category[row.get("categoria") or "Sem categoria"] += amount
        totals_by_method[row.get("forma_pagamento") or "Não informado"] += amount
    total = sum((amount for _, amount, _ in paid), Decimal())
    return selected, paid, total, totals_by_category, totals_by_method


def period_report(rows, start, end, title):
    selected, paid, total, by_category, by_method = summarize(rows, start, end)
    lines = [f"# {title}", "", f"**Período:** {start.strftime('%d/%m/%Y')} a {end.strftime('%d/%m/%Y')}", f"**Faturamento recebido:** {money(total)}", f"**Recebimentos confirmados:** {len(paid)}", f"**Lançamentos no período:** {len(selected)}"]
    if len(selected) > len(paid):
        lines.append(f"**Atenção:** {len(selected) - len(paid)} lançamento(s) sem status Pago.")
    lines += ["", "## Por categoria"]
    lines += [f"- {category}: {money(amount)}" for category, amount in sorted(by_category.items())] or ["- Sem lançamentos pagos."]
    lines += ["", "## Por forma de pagamento"]
    lines += [f"- {method}: {money(amount)}" for method, amount in sorted(by_method.items())] or ["- Sem lançamentos pagos."]
    lines += ["", "## Produção comercial — Paola e Tamires"]
    production = team_production(paid)
    buckets = ("Consultas", "Programas", "Bloqueios", "Procedimentos")
    for member in TEAM_MEMBERS:
        details = "; ".join(
            f"{bucket}: {production[member][bucket][0]} ({money(production[member][bucket][1])})"
            for bucket in buckets
        )
        total_count = sum(production[member][bucket][0] for bucket in production[member])
        total_value = sum((production[member][bucket][1] for bucket in production[member]), Decimal())
        lines.append(f"- **{member}:** {details}. Total: {total_count} recebimentos ({money(total_value)}).")
    return "\n".join(lines)


def historical_report(rows):
    paid_by_month = defaultdict(Decimal)
    count_by_month = defaultdict(int)
    for row_date, amount, row in rows:
        if row.get("status_pagamento", "").strip().lower() in RECEIPT_STATUSES:
            month = row_date.strftime("%Y-%m")
            paid_by_month[month] += amount
            count_by_month[month] += 1
    total = sum(paid_by_month.values(), Decimal())
    first_date = min((row_date for row_date, _, _ in rows), default=None)
    lines = ["# Evolução histórica de faturamento", "", f"**Base desde:** {first_date.strftime('%d/%m/%Y') if first_date else 'sem lançamentos'}", f"**Faturamento acumulado recebido:** {money(total)}", "", "| Mês | Faturamento recebido | Recebimentos confirmados |", "|---|---:|---:|"]
    for month in sorted(paid_by_month):
        lines.append(f"| {month} | {money(paid_by_month[month])} | {count_by_month[month]} |")
    return "\n".join(lines)


def comparison_line(current: Decimal, previous: Decimal, label: str) -> str:
    if previous == 0:
        return f"**Evolução vs. {label}:** sem base comparável."
    variation = (current - previous) / previous * Decimal("100")
    sign = "+" if variation >= 0 else ""
    return f"**Evolução vs. {label}:** {sign}{variation:.1f}% ({money(current - previous)})."


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tipo", choices=["semanal", "mensal", "historico"], required=True)
    parser.add_argument("--data-referencia", type=date.fromisoformat)
    args = parser.parse_args()
    reference = args.data_referencia or datetime.now(TZ).date()
    rows = read_rows()

    if args.tipo == "historico":
        print(historical_report(rows))
        return
    if args.tipo == "semanal":
        start = reference - timedelta(days=reference.weekday())
        _, _, current_total, _, _ = summarize(rows, start, reference)
        previous_start = start - timedelta(days=7)
        previous_end = start - timedelta(days=1)
        _, _, previous_total, _, _ = summarize(rows, previous_start, previous_end)
        print(period_report(rows, start, reference, "Fechamento semanal de faturamento"))
        print("\n" + comparison_line(current_total, previous_total, "semana anterior"))
        return
    last_day_previous_month = reference.replace(day=1) - timedelta(days=1)
    start = last_day_previous_month.replace(day=1)
    _, _, current_total, _, _ = summarize(rows, start, last_day_previous_month)
    previous_end = start - timedelta(days=1)
    previous_start = previous_end.replace(day=1)
    _, _, previous_total, _, _ = summarize(rows, previous_start, previous_end)
    print(period_report(rows, start, last_day_previous_month, "Fechamento mensal de faturamento"))
    print("\n" + comparison_line(current_total, previous_total, "mês anterior"))


if __name__ == "__main__":
    main()
