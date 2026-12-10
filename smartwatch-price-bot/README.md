# ⌚ Bot Monitor de Preços de Smartwatches

Bot em Python que pesquisa automaticamente preços, **promoções**, **cupons** e **menor preço histórico** no **Mercado Livre** e na **Amazon Brasil**, e envia alertas instantâneos no seu **Telegram** para:

- **Samsung Galaxy Watch 8**
- **Amazfit Active Max**
- **Huawei Watch Fit 5**
- **Huawei Watch Fit 5 Pro**

---

## ✨ O que o bot faz

- **Filtro anti-acessórios**: ignora automaticamente pulseiras, películas, capas, carregadores, usados e modelos de gerações anteriores (ex.: separa *Huawei Watch Fit 5* de *Fit 5 Pro*).
- **Detecção de cupons e preço efetivo**: lê cupons de desconto (`R$ XX OFF` ou `XX% OFF`) e calcula o preço final já com cupom aplicado.
- **Histórico de menor preço**: salva automaticamente em `data/state.json` o menor preço já visto e a média recente de cada relógio.
- **Gatilhos de alerta no Telegram**:
  - 🏆 **Menor preço histórico** (novo recorde de preço)
  - 🎯 **Preço-alvo atingido** (se você definir `target_price` no `config.yaml`)
  - 🎟️ **Cupom disponível** em oferta competitiva
  - 🔥 **Promoção** (desconto ≥ 15% sobre o preço original, sem cair em "metade do dobro")
  - 📉 **Queda brusca** (≥ 10% abaixo da média recente)
- **Anti-spam (cooldown)**: não repete alerta da mesma oferta por 12h, a menos que o preço caia ainda mais.
- **Pronto para rodar local OU grátis na nuvem (GitHub Actions)** de hora em hora.

---

## 1️⃣ Como criar seu bot no Telegram (2 minutos)

1. Abra o Telegram e procure por **`@BotFather`**.
2. Envie `/newbot`, escolha um nome e um usuário terminando em `bot` (ex.: `meus_relogios_bot`).
3. O BotFather vai te mandar um **token** (`123456789:ABC...`) — esse é o seu `TELEGRAM_BOT_TOKEN`.
4. **Importante**: clique no link do seu novo bot e aperte **Iniciar (`/start`)** para que ele possa te enviar mensagens.
5. Para descobrir seu **`TELEGRAM_CHAT_ID`**, envie `/start` para o **`@userinfobot`** — ele responde com o número do seu `Id`.

---

## 2️⃣ Rodando no seu computador (Local)

```bash
cd smartwatch-price-bot

# 1. Crie um ambiente virtual e instale as dependências
python3 -m venv .venv
source .venv/bin/activate   # No Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure suas credenciais do Telegram
cp .env.example .env
# Edite o arquivo .env e coloque seu TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID
```

### Comandos disponíveis

```bash
# Testar conexão com o Telegram
python -m smartwatch_bot --test-telegram

# Simular busca sem enviar alertas nem salvar estado
python -m smartwatch_bot --dry-run

# Rodar uma única verificação (ideal para cron / Agendador de Tarefas)
python -m smartwatch_bot --once

# Rodar continuamente no PC (a cada 60 minutos)
python -m smartwatch_bot --loop --interval 60

# Ver resumo dos menores preços já registrados
python -m smartwatch_bot --summary
```

---

## 3️⃣ Rodando grátis na nuvem (GitHub Actions)

O workflow já está pronto em `.github/workflows/price-monitor.yml` e roda **a cada hora**, salvando o histórico em `data/state.json` automaticamente.

1. Crie um repositório no GitHub (pode ser **privado**) e envie esta pasta para lá.
2. No repositório, vá em **Settings → Secrets and variables → Actions → New repository secret** e adicione:
   - `TELEGRAM_BOT_TOKEN`: token do `@BotFather`
   - `TELEGRAM_CHAT_ID`: seu Chat ID
3. Vá na aba **Actions**, selecione **Monitor de Preços de Smartwatches** e clique em **Run workflow** para testar na hora!

---

## ⚙️ Personalizando preços-alvo e filtros

Abra `config.yaml` para ajustar:
- `target_price`: defina um valor (ex.: `target_price: 1500.0`) para ser bipado assim que o relógio atingir esse preço.
- `min_price`: preço mínimo de sanidade para descartar acessórios.
- `min_discount_pct` / `alert_cooldown_hours`: sensibilidade das promoções e intervalo anti-spam.
- Novos modelos: basta adicionar outro bloco em `products:`.
