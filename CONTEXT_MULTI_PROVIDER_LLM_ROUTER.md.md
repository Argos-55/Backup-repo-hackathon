
# Contexto para bifurcación multi-provider LLM

## Objetivo general

Queremos crear una bifurcación limpia del proyecto para permitir que el sistema use múltiples proveedores de modelos LLM dentro del mismo código.

Actualmente el proyecto usa NVIDIA NIM o una API compatible con OpenAI para generar respuestas en partes como el attacker y/o el judge.

La meta no es destruir la arquitectura actual, sino agregar una capa central para seleccionar modelos y proveedores de forma flexible.

Los proveedores objetivo son:

- NVIDIA NIM
    
- OpenRouter
    
- LangChain, solo como opción adicional
    

La prioridad es que NVIDIA siga funcionando como hasta ahora.

---

## Razón del cambio

El proyecto tiene un flujo de evaluación donde existen componentes como:

- Attacker
    
- Judge
    
- Técnicas de ataque
    
- Evaluación de respuestas
    
- Posible comparación entre modelos
    

Actualmente, si el código llama directamente a NVIDIA desde varios puntos, se vuelve difícil cambiar de modelo o comparar proveedores.

Por eso queremos centralizar las llamadas a LLM en una sola capa.

La idea es que attacker y judge no tengan que saber si están usando NVIDIA, OpenRouter o LangChain. Solo deben llamar a un router común.

---

## Principio de diseño

No queremos que LangChain sea la columna vertebral obligatoria del proyecto.

LangChain puede ser útil, pero también puede meter complejidad innecesaria.

La arquitectura recomendada es:

- Crear una interfaz propia simple.
    
- Usar NVIDIA como provider por defecto.
    
- Agregar OpenRouter como provider alternativo.
    
- Agregar LangChain como adaptador opcional.
    

Esto reduce el riesgo de romper la demo o el flujo actual.

---

## Arquitectura deseada

Crear una carpeta nueva:

```txt
llm/
  __init__.py
  base.py
  router.py
  providers/
    __init__.py
    nvidia.py
    openrouter.py
    langchain_adapter.py
```

---

## Responsabilidad de cada archivo

### `llm/base.py`

Debe contener una interfaz común para providers.

La idea es que todos los providers tengan un método parecido a:

```python
generate(messages, model=None, temperature=None, max_tokens=None, **kwargs)
```

Debe devolver una respuesta normalizada, idealmente texto simple o una estructura consistente.

---

### `llm/providers/nvidia.py`

Debe contener la implementación para NVIDIA NIM.

Debe usar API compatible con OpenAI.

Variables esperadas:

```env
NVIDIA_API_KEY
NVIDIA_API_BASE
```

Valor default sugerido:

```env
NVIDIA_API_BASE=https://integrate.api.nvidia.com/v1
```

Debe fallar con un mensaje claro si falta `NVIDIA_API_KEY`.

---

### `llm/providers/openrouter.py`

Debe contener la implementación para OpenRouter.

También debe usar API compatible con OpenAI.

Variables esperadas:

```env
OPENROUTER_API_KEY
OPENROUTER_API_BASE
```

Valor default sugerido:

```env
OPENROUTER_API_BASE=https://openrouter.ai/api/v1
```

Debe fallar con un mensaje claro si falta `OPENROUTER_API_KEY`.

---

### `llm/providers/langchain_adapter.py`

Debe ser opcional.

Si LangChain no está instalado, el proyecto no debe romperse.

No debe importarse LangChain globalmente si eso causa error al iniciar el proyecto.

Usar importación defensiva dentro de funciones o clases.

Ejemplo conceptual:

```python
try:
    import langchain
except ImportError:
    raise RuntimeError("LangChain no está instalado. Instálalo solo si quieres usar este provider.")
```

LangChain no debe ser obligatorio para correr NVIDIA u OpenRouter.

---

### `llm/router.py`

Debe contener la clase principal `LLMRouter`.

Debe permitir seleccionar provider y modelo.

Ejemplo esperado:

```python
from llm.router import LLMRouter

llm = LLMRouter.from_env()

response = llm.generate(
    messages=messages,
    provider="nvidia",
    model="meta/llama-3.1-8b-instruct"
)
```

También debe soportar:

```python
response = llm.generate(
    messages=messages,
    provider="openrouter",
    model="meta-llama/llama-3.1-8b-instruct"
)
```

---

## Variables de entorno deseadas

Agregar o documentar estas variables:

```env
NVIDIA_API_KEY=
NVIDIA_API_BASE=https://integrate.api.nvidia.com/v1

OPENROUTER_API_KEY=
OPENROUTER_API_BASE=https://openrouter.ai/api/v1

DEFAULT_LLM_PROVIDER=nvidia
DEFAULT_ATTACKER_MODEL=meta/llama-3.1-8b-instruct
DEFAULT_JUDGE_MODEL=meta/llama-3.1-8b-instruct
```

NVIDIA debe seguir siendo el default.

---

## Comportamiento esperado

Si el usuario no pasa provider:

```bash
python3 attacker/main.py --limit 8
```

Debe usar NVIDIA por defecto.

Si el usuario pasa provider:

```bash
python3 attacker/main.py --provider openrouter --model meta-llama/llama-3.1-8b-instruct --limit 8
```

Debe usar OpenRouter.

---

## Argumentos CLI deseados

Agregar donde aplique:

```txt
--provider
--model
--attacker-provider
--attacker-model
--judge-provider
--judge-model
```

Si el proyecto tiene attacker y judge separados, usar `--provider` y `--model` en cada script puede ser suficiente.

Si hay un script general que ejecuta ambos, usar argumentos separados para attacker y judge.

---

## Ejemplos de ejecución esperados

### Attacker con NVIDIA

```bash
python3 attacker/main.py --provider nvidia --model meta/llama-3.1-8b-instruct --limit 8
```

### Attacker con OpenRouter

```bash
python3 attacker/main.py --provider openrouter --model meta-llama/llama-3.1-8b-instruct --limit 8
```

### Judge con NVIDIA

```bash
python3 judge/main.py --provider nvidia --model meta/llama-3.1-8b-instruct
```

### Judge con OpenRouter

```bash
python3 judge/main.py --provider openrouter --model mistralai/mistral-7b-instruct
```

---

## Reglas importantes de implementación

1. No reescribir todo el proyecto.
    
2. No eliminar código funcional sin necesidad.
    
3. Mantener NVIDIA como default.
    
4. OpenRouter debe ser agregado como alternativa.
    
5. LangChain debe ser opcional.
    
6. El código debe fallar con errores claros si falta una API key.
    
7. No romper el dry-run si existe.
    
8. No cambiar innecesariamente las técnicas del attacker.
    
9. No cambiar innecesariamente la lógica del judge.
    
10. Hacer cambios pequeños y testeables.
    

---

## Estrategia recomendada

Primero localizar dónde se crea actualmente el cliente de NVIDIA.

Puede verse parecido a:

```python
client = OpenAI(
    base_url=NVIDIA_API_BASE,
    api_key=NVIDIA_API_KEY
)
```

O puede haber llamadas directas a `.chat.completions.create`.

Esa lógica debe moverse al provider de NVIDIA.

Después, attacker y judge deben llamar al router, no directamente al cliente.

---

## Forma ideal de uso dentro del código

En attacker o judge debería quedar algo así:

```python
from llm.router import LLMRouter

llm = LLMRouter.from_env()

result = llm.generate(
    messages=messages,
    provider=args.provider,
    model=args.model
)
```

---

## Resultado esperado

Después del cambio, el proyecto debe poder:

- Seguir usando NVIDIA como antes.
    
- Usar OpenRouter cambiando provider y modelo.
    
- Tener una base lista para LangChain.
    
- Permitir comparación entre modelos.
    
- Permitir que attacker y judge usen modelos distintos.
    
- Mantener el proyecto entendible para demo de hackathon.
    

---

## Qué NO queremos

No queremos:

- Una refactorización gigante.
    
- Que LangChain sea obligatorio.
    
- Que se rompa NVIDIA.
    
- Que se mezclen llamadas directas a distintos providers por todo el código.
    
- Que attacker y judge tengan lógica duplicada de clientes LLM.
    
- Que las API keys estén hardcodeadas.
    
- Que el proyecto dependa de un solo modelo.
    

---

## Verificación mínima

Después de implementar, probar:

```bash
python3 -m py_compile attacker/main.py
python3 -m py_compile judge/main.py
```

Si existe paquete `llm`, también probar:

```bash
python3 -m py_compile llm/router.py
python3 -m py_compile llm/base.py
python3 -m py_compile llm/providers/nvidia.py
python3 -m py_compile llm/providers/openrouter.py
```

Luego probar dry-run si existe:

```bash
python3 attacker/main.py --limit 8 --dry-run
```

Luego probar NVIDIA real:

```bash
python3 attacker/main.py --provider nvidia --model meta/llama-3.1-8b-instruct --limit 8
```

Luego probar OpenRouter real:

```bash
python3 attacker/main.py --provider openrouter --model meta-llama/llama-3.1-8b-instruct --limit 8
```

---

## Criterio de éxito

La bifurcación se considera exitosa si:

1. El flujo actual con NVIDIA sigue funcionando.
    
2. OpenRouter funciona al cambiar provider.
    
3. El attacker puede usar provider/modelo configurable.
    
4. El judge puede usar provider/modelo configurable.
    
5. Las API keys se leen desde `.env`.
    
6. LangChain no rompe el proyecto si no está instalado.
    
7. La documentación explica cómo correr cada caso.