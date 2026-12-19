# Critério de reconhecimento de recebimentos

## Regra vigente

Todo valor efetivamente recebido deve compor o faturamento do mês da sua
`data_lancamento`, mesmo quando o pagamento estiver identificado como
**Pagamento parcial**.

O status **Pagamento parcial** indica somente que pode haver saldo pendente no
acordo ou no atendimento. Ele não transforma em pendente o valor que já foi
confirmado por comprovante ou outro registro financeiro.

## Aplicação no relatório

- Incluir os registros com `status_pagamento` igual a `Pago`.
- Incluir os registros com `status_pagamento` igual a `Pagamento parcial`.
- Excluir apenas lançamentos sem confirmação de recebimento ou que tenham sido
  estornados/cancelados, quando esses status existirem na base.
- Lançar complementos futuros na data em que forem efetivamente recebidos; não
  antecipá-los ao mês do primeiro pagamento.

Essa regra vale para consultas, programas e procedimentos. Foi formalizada em
19/12/2026 após auditoria do fechamento de dezembro.
