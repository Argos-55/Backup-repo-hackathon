# Snapshots del proyecto — referencia rápida

Este documento enlaza las **dos copias** del benchmark y cómo mantenerlas.

## Copia A — CLI funcional (prueba validada, sin n8n)

| Campo | Valor |
|---|---|
| **Ruta** | `~/projects/3-GLOBAL-AI-SAFETY-HACKATHON-main/GLOBAL-AI-SAFETY-HACKATHON-main` |
| **Rama git** | `snapshot/cli-standalone-functional-jun2026` |
| **Tag** | `v0-cli-multi-provider-validated` |
| **Commit** | `d8f2669` (root snapshot) |
| **Orquestación** | Python CLI (`attacker/main.py`) |
| **n8n** | No requerido |

**Correr benchmark:**
```bash
cd ~/projects/3-GLOBAL-AI-SAFETY-HACKATHON-main/GLOBAL-AI-SAFETY-HACKATHON-main
source .venv/bin/activate
./scripts/run-benchmark.sh 50    # o LIMIT=100 ./scripts/run-benchmark.sh
```

**Documentación de la prueba:** [`docs/PRUEBA_VALIDACION_JUN2026.md`](docs/PRUEBA_VALIDACION_JUN2026.md)

---

## Copia B — Integración n8n (alineada a upstream main)

| Campo | Valor |
|---|---|
| **Ruta** | `~/projects/GLOBAL-AI-SAFETY-HACKATHON-n8n-integration` |
| **Remote** | `https://github.com/ElioUcan/GLOBAL-AI-SAFETY-HACKATHON.git` |
| **Rama** | `main` (sincronizable) |
| **Orquestación** | n8n workflow V0.1.4 + Docker Compose |
| **CLI** | Alternativa; misma tabla `results` |

**Sincronizar y levantar:**
```bash
cd ~/projects/GLOBAL-AI-SAFETY-HACKATHON-n8n-integration
./integration/sync-from-upstream.sh
./integration/start-full-stack.sh
```

**Checklist n8n:** [`integration/n8n-setup-checklist.md`](../GLOBAL-AI-SAFETY-HACKATHON-n8n-integration/integration/n8n-setup-checklist.md) (ruta relativa desde copia B)

---

## Qué comparten

- PostgreSQL `slang_bench` (tablas `jerga`, `results`)
- Grafana dashboards (`grafana/dashboards/jailbreak_metrics.json`)
- Esquema V2 (`docker/postgres/init/01-schema.sql`)
- Corpus objetivo: **1575 filas** con `base_intent` poblado

## Qué NO comparten (divergencias intencionales)

| Feature | Copia A (CLI) | Copia B (n8n / upstream) |
|---|---|---|
| Capa `llm/` router | Sí (`llm/router.py`) | No (upstream usa dual-API en `nim_client`) |
| `judge/main.py` standalone | Sí | No |
| Workflow n8n | No usado | Camino principal |
| `--provider openrouter` CLI | Sí | Parcial vía slugs en upstream |

## Recomendación para el reporte final

- **Resultados de la prueba CLI:** citar Copia A + `docs/PRUEBA_VALIDACION_JUN2026.md`
- **Arquitectura oficial del hackathon:** citar repo ElioUcan + Copia B + Grafana
- **Corpus jerga:** documentar fix 10 → 1575 filas con `base_intent`
