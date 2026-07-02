# Decision flow

How the orchestration layer arbitrates, per question, between you.com's direct answer
("safe") and its own decompose-and-recompute answer ("structured"). Every path keeps
you.com's answer **except** `panel:B` — a confident recompute that disagrees *and* wins
the 2-verifier panel 2/2. That single override path is the structural reason for **zero
regressions**.

![Decision flow](orch_you_T3_flow.png)

```mermaid
flowchart TD
    Q([Question]) --> U{Open-universe scan?<br/>e.g. among ALL Nasdaq…}
    U -->|yes| A1[abstain:<br/>undecomposable]
    U -->|no| PAR[Run BOTH in parallel]

    PAR --> SAFE[you.com deep call<br/>&#40;SAFE answer&#41;]
    PAR --> STR[decompose → union of K plans<br/>→ retrieve each hop via you.com<br/>→ recompute + self-confidence]

    SAFE --> C{Recompute confident?<br/>evidence sufficient<br/>+ no failed hop<br/>+ confidence ≥ 0.7}
    STR --> C
    C -->|no| A2[abstain:<br/>low-confidence]
    C -->|yes| AG{Recompute agrees<br/>with you.com?}

    AG -->|yes| AGS[agree → safe]
    AG -->|no| PANEL[Convene 2-verifier panel<br/>arithmetic + skeptic]
    PANEL --> V{≥ 2 of 2 vote<br/>for recompute?}
    V -->|no · e.g. 1/2| PA[panel:A]
    V -->|yes · 2/2| PB[panel:B]

    A1 --> KEEP([KEEP you.com's answer])
    A2 --> KEEP
    AGS --> KEEP
    PA --> KEEP
    PB --> OVER([OVERRIDE with recompute])

    style KEEP fill:#d4edda,stroke:#28a745,color:#000
    style OVER fill:#cce5ff,stroke:#0066cc,color:#000
    style A1 fill:#f8f9fa,stroke:#adb5bd,color:#000
    style A2 fill:#f8f9fa,stroke:#adb5bd,color:#000
    style AGS fill:#f8f9fa,stroke:#adb5bd,color:#000
    style PA fill:#f8f9fa,stroke:#adb5bd,color:#000
    style PB fill:#fff3cd,stroke:#ffc107,color:#000
```
