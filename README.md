# SENTINEL — Autonomous Emergency Intelligence Platform

> **QX HackQuantum for Social Good — Problem #16 | SDGs 3, 11, 16**  
> Real Quantum ML + Post-Quantum Cryptography + 5 Mastra AI Agents

## Architecture

```
PREDICT  →  PennyLane VQC (6 qubits, 3 layers, parameter-shift rule)
RESPOND  →  5 Mastra agents + 4 MCP tools (News, Weather, Notion, Slack)
PROTECT  →  CRYSTALS-Kyber768 KEM + Dilithium3 signatures
DISPATCH →  QUBO Simulated Annealing (D-Wave math on classical hardware)
```

## FREE APIs Used

| Service | Free Tier |
|---------|-----------|
| OpenRouter | Free models: `meta-llama/llama-3.1-8b-instruct:free` — no billing |
| NewsAPI | 100 requests/day — no credit card |
| OpenWeather | 60 calls/min — free forever |
| Notion | Free personal plan |
| Slack | Free webhooks |

## Quick Start

### Step 1 — Install Python deps
```bash
cd sentinel/backend
pip install -r requirements.txt
```

### Step 2 — Train the QML model (MANDATORY — ~5 min)
```bash
cd sentinel/backend
python qml/train.py
```

Output:
```
SENTINEL — Quantum ML Training
Architecture: VQC | 6 qubits | 3 layers
...
Best validation accuracy: 0.XXX
Weights saved → qml/saved/weights.npy
```

### Step 3 — Start the backend
```bash
cd sentinel/backend
uvicorn main:app --reload --port 8000
```

### Step 4 — Configure frontend API keys
```bash
cd sentinel/frontend
# Edit .env.local:
# OPENROUTER_API_KEY=sk-or-v1-xxx  ← sign up free at openrouter.ai
# NEWS_API_KEY=xxx                  ← optional (graceful fallback)
# OPENWEATHER_API_KEY=xxx           ← optional (graceful fallback)
```

### Step 5 — Start the frontend
```bash
cd sentinel/frontend
npm install
npm run dev
```

### Step 6 — Open http://localhost:3000

### Step 7 — Click "🚨 TRIGGER MASS CASUALTY SCENARIO"

Watch:
1. QML probability spikes to 85%+
2. Sentinel agent checks NewsAPI + Weather
3. 3 incidents appear on the tactical map
4. Triage classifies severity for each
5. QUBO dispatch assigns optimal units
6. Coordinator logs to Notion + Slack
7. Commander writes strategic situation report
8. Every decision signed with Dilithium3

---

## The Demo Moment

> *"From zero awareness to full situational intelligence — 8 seconds.  
> Post-quantum secured. Quantum ML powered. Agent orchestrated."*

1. Point to QML brain — probability at 18% — "The system is calm"
2. Click TRIGGER
3. Probability spikes to 89% — "EMERGENCY PREDICTED"
4. Three simultaneous incidents hit the map
5. Watch 5 agents fire in cascade with typing animation
6. Show Notion page created live
7. Show Slack alert on your phone
8. Show Dilithium3 signature on every decision

---

## Technical Depth

### Quantum ML
- Variational Quantum Classifier — 6 qubits, 3 layers, 36 trainable parameters
- AngleEmbedding: classical features → qubit rotations
- Circular CNOT entanglement: quantum correlation between all 6 signals  
- Parameter-shift rule: quantum-native gradient computation
- Trained on 400 samples, validated on 100

### Post-Quantum Cryptography
- CRYSTALS-Kyber768: 1184-byte public key, NIST Level 3
- CRYSTALS-Dilithium3: 1952-byte public key, 3293-byte signatures
- Every agent decision signed and audited in SQLite

### QUBO Optimization
- Same QUBO formulation as D-Wave quantum annealer
- Simulated annealing: T=100 → T_min=0.1, 95% cooling rate
- Optimizes: distance, requirements, availability constraints simultaneously

### Mastra Agents
- Sentinel: validates QML with news + weather MCP tools
- Triage: classifies emergency type and resource requirements
- Dispatch: translates QUBO results → orders, sends Slack alerts
- Coordinator: responder briefings, Notion ops log
- Commander: strategic oversight, situation reports
