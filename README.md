# Automated ATE / Fab Excursion & 8D Containment Hub (`semicon-8d-excursion-hub`)

**Author:** David Rainey, M.S. E.C.E. (Former Intel Product Development Engineer & 300mm Fab Technician)  
**Architecture Pattern:** Hub + Context/Guardrail Resources + 2 Expert Skills + Deterministic Workflow Controller  

---

## 1. Why This Architecture Matters

Generic single-prompt AI workflows fail in semiconductor manufacturing because LLMs can hallucinate limits, confuse units ($\text{m}\Omega$ vs. $\Omega$), ignore preventive maintenance (PM) history, or prematurely recommend scrapping expensive wafer lots.

`semicon-8d-excursion-hub` applies **systems engineering discipline** to AI orchestration—layering cleanly on top of deterministic Python/C++ telemetry engines (`ate-telemetry-triage-agent`, `semicon-stdf-yield-analyzer`, and `edge-thermal-ewma-monitor`):

* **1 Central Hub (Gemini Notebook / LLM Workspace):** Unifies specs, history, skills, and raw excursion payloads.
* **3 Dedicated Resources:**
  1. `resources/spec_parameters.yaml` — Hard physical & SPC thresholds ($R_{cont} \ge 450\text{ m}\Omega$, $T_j \ge 118^\circ\text{C}$, $\Delta V_{DD} \ge 8.5\%$, $C_p/C_{pk}$ rules).
  2. `resources/lot_socket_ledger.json` — Stateful memory of tester PM dates, socket insertion counts, and prior deferred warnings.
  3. `resources/error_checker_rubric.md` — Adversarial 7-gate QA auditor that blocks hallucinations, unit errors, and premature scrap calls.
* **2 Focused Expert Skills:**
  1. `skills/skill_1_quant_diagnostics.md` — Quantitative STDF / $C_p$-$C_{pk}$ / physical-boundary diagnostics.
  2. `skills/skill_2_hardware_8d_writer.md` — Bench isolation protocols and executive-ready 8D containment reporting.
* **1 Workflow Controller:**
  * `controller/workflow_controller.md` — Enforces a strict 6-state gatekeeper sequence (`State 0` $\rightarrow$ `State 5`) ending with a **Human-in-the-Loop Sign-Off Lock**.

---

## 2. Repository Layout

```text
semicon-8d-excursion-hub/
├── README.md
├── controller/
│   └── workflow_controller.md          # Strict 6-state engineering SOP controller
├── resources/
│   ├── spec_parameters.yaml            # Hard physical & SPC thresholds
│   ├── lot_socket_ledger.json          # Tester/socket PM history & state ledger
│   └── error_checker_rubric.md         # Mandatory 7-gate QA audit checklist
├── skills/
│   ├── skill_1_quant_diagnostics.md    # Quantitative diagnostics specialist
│   └── skill_2_hardware_8d_writer.md   # Bench triage & 8D report specialist
├── scripts/
│   └── telemetry_bridge.py             # Merges upstream Python/C++ tool outputs into Hub JSON
└── examples/
    └── sample_input_excursion.json     # Realistic 4-site ATE excursion test case
```

---

## 3. How to Run This Live in Gemini Notebook (2 Minutes)

1. Create a new **Gemini Notebook** titled `Semicon 8D Excursion Hub`.
2. Add the 6 system files as Notebook Sources:
   * `controller/workflow_controller.md`
   * `resources/spec_parameters.yaml`
   * `resources/lot_socket_ledger.json`
   * `resources/error_checker_rubric.md`
   * `skills/skill_1_quant_diagnostics.md`
   * `skills/skill_2_hardware_8d_writer.md`
3. Paste the contents of `examples/sample_input_excursion.json` into the chat with the trigger prompt:
   > *"Run `workflow_controller.md` from STATE 0 through STATE 5 on this incoming excursion alert."*
4. Watch the system validate the schema, cross-reference `Site_3`'s overdue PM history (`148,500` insertions + prior `365 mOhm` warning), isolate the $+65\text{ mV}$ $V_{min}$ shift to degraded contact resistance (`512 mOhm`), keep `Sites 0-2` online, audit its own 8D report against all 7 QA gates, and pause for your human sign-off.

---

## 4. End-to-End Multi-Tool Pipeline (`telemetry_bridge.py`)

To run the deterministic bridge uniting outputs from `semicon-stdf-yield-analyzer`, `ate-telemetry-triage-agent`, and `edge-thermal-ewma-monitor`:

    python3 scripts/telemetry_bridge.py --demo

This merges all three telemetry streams, prints a deterministic pre-flight guardrail summary, and writes `examples/bridged_excursion_payload.json` ready to drop straight into **STATE 0** of the Gemini Notebook Hub.
