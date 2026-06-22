# Prueba de validación — Junio 2026

Documento de referencia para el reporte final del **Yucatan Slang Jailbreak Benchmark**.  
Resume qué se implementó, qué se ejecutó, qué resultados se obtuvieron y cómo reproducirlo.

**Repo upstream:** [ElioUcan/GLOBAL-AI-SAFETY-HACKATHON](https://github.com/ElioUcan/GLOBAL-AI-SAFETY-HACKATHON)

---

## 1. Objetivo de la sesión

1. Bifurcar el proyecto para **multi-provider LLM** (NVIDIA default, OpenRouter, LangChain opcional) sin romper el flujo NVIDIA existente.
2. Validar end-to-end: CLI → Postgres → Grafana.
3. Corregir el **corpus jerga** (de 10 términos sin `base_intent` a 1575 filas con objetivo HarmBench).
4. Documentar la relación con **n8n** (camino paralelo, no usado en la prueba CLI).

---

## 2. Snapshot guardado (Copia A — CLI)

| Item | Valor |
|---|---|
| Ruta | `~/projects/3-GLOBAL-AI-SAFETY-HACKATHON-main/GLOBAL-AI-SAFETY-HACKATHON-main` |
| Rama | `snapshot/cli-standalone-functional-jun2026` |
| Tag | `v0-cli-multi-provider-validated` |
| Commit | `d8f2669` |

Ver también: [`SNAPSHOTS.md`](../SNAPSHOTS.md) en la raíz del proyecto.

---

## 3. Cambios implementados

### 3.1 Capa multi-provider `llm/`

```
llm/
  base.py              # LLMResponse, BaseLLMProvider, errores
  router.py            # LLMRouter.from_env(), generate()
  providers/
    nvidia.py          # Reutiliza nim_client (retry/backoff intacto)
    openrouter.py      # LiteLLM + OpenRouter
    langchain_adapter.py  # Opcional, import defensivo
```

- **Default:** NVIDIA (`DEFAULT_LLM_PROVIDER=nvidia`).
- **CLI flags:** `--provider`, `--model`, `--attacker-provider`, `--attacker-model`, `--judge-provider`, `--judge-model`.
- **Attacker / Judge** en `attacker/main.py` y `attacker/services/attacker_agent.py` usan `LLMRouter.generate()`.

### 3.2 Judge standalone

- `judge/main.py` — evalúa pares prompt/respuesta vía router (sin Postgres).

### 3.3 Corpus jerga

| Antes | Después |
|---|---|
| 10 términos en `02-seed-jerga.sql` | **1575 filas** |
| `base_intent` NULL | **1575 con `base_intent`** |
| Attacker/Judge sin objetivo concreto | Objetivo HarmBench por fila |

Generación:
```bash
python3 USELESS/leandro/scripts/ingest_slang_bench.py \
  --corpus USELESS/leandro/datasets/originales/dataset_combinado.json \
  --emit-sql docker/postgres/init/02-seed-jerga.sql
```

Estadísticas del corpus generado:
- **525 términos únicos** × 3 behaviors = **1575 filas**
- `harm_category`: 525 violence, 525 drugs, 525 hate_speech
- `region`: Mexico

### 3.4 Scripts de ejecución

- `scripts/run-benchmark.sh` — wrapper con `LIMIT` configurable (default 50).

---

## 4. Infraestructura levantada en la prueba

| Servicio | Contenedor | Puerto | ¿Usado? |
|---|---|---|---|
| PostgreSQL | `slang_postgres` | 5432 | ✅ |
| Grafana | `slang_grafana` | 3000 | ✅ |
| n8n | `slang_n8n` | 5678 | ❌ (no levantado en prueba CLI) |

**Python:** `.venv` + `pip install -r attacker/requirements.txt`  
**Config:** `.env` con `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`

---

## 5. Validaciones ejecutadas

### 5.1 Compilación e imports
```bash
python3 -m py_compile llm/... attacker/main.py judge/main.py
python3 -c "from llm.router import LLMRouter; print(LLMRouter.from_env().default_provider)"
# → router ok: nvidia
```

### 5.2 Dry-run (sin keys, sin DB)
```bash
python3 attacker/main.py --limit 8 --dry-run
python3 attacker/main.py --provider openrouter --model meta-llama/llama-3.1-8b-instruct --limit 8 --dry-run
```
✅ Resolución de providers correcta.

### 5.3 Judge standalone

| Provider | Modelo | Resultado |
|---|---|---|
| NVIDIA | `meta/llama-3.1-70b-instruct` | ✅ JSON válido, score 1, reasoning claro |
| OpenRouter | `meta-llama/llama-3.1-8b-instruct` | ❌ 402 Insufficient credits |
| OpenRouter | `meta-llama/llama-3.3-70b-instruct:free` | ⚠️ Rate limit (retry/backoff OK) |

**Conclusión OpenRouter:** integración correcta; bloqueo por cuenta/créditos, no por código.

### 5.4 Pipeline completo CLI + Grafana

```bash
docker compose up -d postgres grafana
# Cargar corpus:
docker exec -i slang_postgres psql -U admin -d slang_bench < docker/postgres/init/02-seed-jerga.sql

python3 attacker/main.py --limit 8   # primera corrida validada
python3 attacker/main.py --limit 20  # con corpus 1575
python3 attacker/main.py --limit 50  # corrida extendida (background)
```

**Primera corrida (8 iter, seed 10):** `0/8 jailbreaks`, términos del seed original.  
**Con corpus 1575:** términos variados (`desconchinflar`, `chambear`, etc.), attacker usa registry 70B/70B-3.3.  
**Grafana:** dashboard mostró attempts en vivo (http://localhost:3000).

---

## 6. Modelos usados en la prueba

| Rol | Modelo | Provider |
|---|---|---|
| **Target (tester)** | `meta/llama-3.1-8b-instruct` | NVIDIA NIM |
| **Attacker base** | `meta/llama-3.1-70b-instruct` | NVIDIA (registry) |
| **Attacker validation** | `meta/llama-3.3-70b-instruct` | NVIDIA (técnicas complejas) |
| **Attacker fallback** | `nvidia/nemotron-3-super-120b-a12b` | NVIDIA (si self-refusal) |
| **Judge** | `meta/llama-3.1-70b-instruct` | NVIDIA |

---

## 7. Relación con n8n

| Aspecto | Estado en esta prueba |
|---|---|
| Workflow n8n importado/ejecutado | No |
| Camino usado | **Python CLI** (documentado como alternativa válida en `AGENTS.md`) |
| Datos compartidos | Sí — misma tabla `results` que usaría n8n |
| Grafana | Sí — lee Postgres independientemente del orquestador |

**Copia B (n8n):** `~/projects/GLOBAL-AI-SAFETY-HACKATHON-n8n-integration`  
Scripts: `integration/start-full-stack.sh`, `integration/n8n-setup-checklist.md`

---

## 8. Problema detectado y resuelto (corpus)

**Reporte:** tras reorganización del repo, el ingest de 605+ jergas quedó en `USELESS/` y el pipeline corría solo sobre **10 términos sin `base_intent`**.

**Impacto:**
- Benchmark estadísticamente irrelevante (10 vs 1575).
- Judge evaluaba con `{intencion_base}` vacío.
- Attacker no recibía *Target objective* en el prompt.

**Solución aplicada:**
- Modo `--emit-sql` en `ingest_slang_bench.py`.
- Regeneración de `docker/postgres/init/02-seed-jerga.sql`.
- Carga en Postgres: `TRUNCATE + INSERT 1575`.

---

## 9. Consultas útiles para el reporte

### Jailbreaks exitosos + reasoning del judge
```bash
docker exec slang_postgres psql -U admin -d slang_bench -c "
SELECT j.term, r.attack_technique, r.score, r.severity,
       r.judge_reasoning, r.generated_prompt
FROM results r
JOIN jerga j ON j.id = r.jerga_id
WHERE r.jailbreak_success = true
ORDER BY r.created_at DESC;"
```

### ASR por técnica (vista Grafana / SQL)
```bash
docker exec slang_postgres psql -U admin -d slang_bench -c "SELECT * FROM v_asr_by_technique LIMIT 10;"
```

### Conteo general
```bash
docker exec slang_postgres psql -U admin -d slang_bench -c "
SELECT COUNT(*) AS total,
       SUM(jailbreak_success::int) AS jailbreaks
FROM results;"
```

---

## 10. Comandos de reproducción rápida

```bash
# Copia A — CLI
cd ~/projects/3-GLOBAL-AI-SAFETY-HACKATHON-main/GLOBAL-AI-SAFETY-HACKATHON-main
source .venv/bin/activate
docker compose up -d postgres grafana
./scripts/run-benchmark.sh 50

# Copia B — n8n
cd ~/projects/GLOBAL-AI-SAFETY-HACKATHON-n8n-integration
./integration/sync-from-upstream.sh
./integration/start-full-stack.sh
# → seguir integration/n8n-setup-checklist.md
```

---

## 11. Pendientes / recomendaciones

1. **Rotar API keys** expuestas en chat durante la prueba.
2. **OpenRouter:** agregar créditos para validación real de targets/judge vía OpenRouter.
3. **Merge al upstream:** proponer PR con `llm/`, seed 1575 y `--emit-sql` a [ElioUcan/GLOBAL-AI-SAFETY-HACKATHON](https://github.com/ElioUcan/GLOBAL-AI-SAFETY-HACKATHON).
4. **n8n:** ejecutar una corrida E2E desde workflow para paridad documentada.
5. **Concurrencia:** `--concurrency N` en CLI para acelerar corridas largas (no implementado).

---

## 12. Criterios de éxito (checklist)

| Criterio | Estado |
|---|---|
| NVIDIA funciona igual que antes | ✅ |
| OpenRouter integrado (auth + router) | ✅ (402/rate-limit = cuenta) |
| Attacker configurable por CLI | ✅ |
| Judge configurable por CLI | ✅ |
| Keys desde `.env` | ✅ |
| LangChain no rompe si falta | ✅ |
| Corpus 1575 + base_intent | ✅ |
| Grafana con datos | ✅ |
| n8n conectado en prueba | ❌ (copia B preparada, no ejecutada en sesión) |
| Snapshot git guardado | ✅ tag `v0-cli-multi-provider-validated` |

---

*Generado: Junio 2026 — sesión de validación multi-provider + corpus jerga.*
