import json
from pathlib import Path
from openai import OpenAI

from app.models.evaluation import AIResponse
from app.models.file import File


class LLMClient:
    def __init__(self, api_key: str):
        self.client = OpenAI(api_key=api_key)

    # =========================================================
    # TRANSCRIPCIÓN
    # =========================================================
    def transcribe_audio(self, audio_path: str) -> list[dict]:
        """
        Transcribe audio with diarization and normalize to:
        [
        { "role": "agent", "content": "..." },
        { "role": "client", "content": "..." }
        ]
        """

        with open(audio_path, "rb") as audio_file:
            transcription = self.client.audio.transcriptions.create(
                file=audio_file,
                model="gpt-4o-transcribe-diarize",
                response_format="diarized_json",
                chunking_strategy="auto"
            )

        data = transcription.model_dump()

        segments = data.get("segments", [])

        if not segments:
            return []

        # -------------------------------------------------
        # Detectar speaker del agente (el que inicia formalmente)
        # -------------------------------------------------
        agent_speaker = None

        for seg in segments:
            text = seg.get("text", "").lower()
            if "me comunico" in text or "mi nombre es" in text:
                agent_speaker = seg["speaker"]
                break

        # fallback seguro
        if agent_speaker is None:
            agent_speaker = segments[0]["speaker"]

        # -------------------------------------------------
        # Mapear speakers → roles
        # -------------------------------------------------
        speaker_role_map = {}

        for seg in segments:
            spk = seg["speaker"]
            if spk not in speaker_role_map:
                speaker_role_map[spk] = (
                    "agent" if spk == agent_speaker else "client"
                )

        # -------------------------------------------------
        # Agrupar texto consecutivo por rol
        # -------------------------------------------------
        normalized = []
        current_role = None
        buffer = []

        for seg in segments:
            role = speaker_role_map[seg["speaker"]]
            text = seg.get("text", "").strip()

            if not text:
                continue

            if role != current_role:
                if buffer:
                    normalized.append({
                        "role": current_role,
                        "content": " ".join(buffer).strip()
                    })
                buffer = [text]
                current_role = role
            else:
                buffer.append(text)

        # último bloque
        if buffer:
            normalized.append({
                "role": current_role,
                "content": " ".join(buffer).strip()
            })

        return normalized

    # =========================================================
    # CLIENTE – MOTIVO DE NO PAGO
    # =========================================================
    def evaluate_motivo_no_pago(self, client_text: str, catalog: list[dict]) -> dict:

        prompt = f"""
Eres un ANALISTA EXPERTO en COBRANZA FINANCIERA.

Tu tarea es identificar el MOTIVO DE NO PAGO
mencionado EXPLÍCITAMENTE por el CLIENTE.

Debes usar ÚNICA y EXCLUSIVAMENTE
el CATÁLOGO proporcionado (RAG).
No puedes crear, inferir ni combinar categorías.

==================================================
CATÁLOGO OFICIAL DE MOTIVOS (JSON)
==================================================
{json.dumps(catalog, ensure_ascii=False)}

==================================================
TRANSCRIPCIÓN DEL CLIENTE
==================================================
\"\"\"
{client_text}
\"\"\"

==================================================
REGLAS DE EVALUACIÓN (OBLIGATORIAS)
==================================================

1) SOLO se considera lo que el CLIENTE dice explícitamente.
   - No interpretes.
   - No infieras causas implícitas.
   - No completes información.

2) Selecciona UNA ÚNICA situación del catálogo.
   - No mezcles categorías.
   - No generes subcategorías nuevas.

3) Si el cliente:
   - No menciona una causa concreta
   - Habla de pagar después sin explicar por qué
   - Solo confirma o niega pago
   → Debes responder: "NO MENCIONA".

4) El campo "evidence" debe:
   - Citar o parafrasear textualmente lo dicho por el cliente
   - No incluir interpretación ni conclusión adicional

5) Nivel de confianza:
   - "alta": el cliente menciona el motivo de forma directa y clara
   - "media": el motivo es mencionado, pero con ambigüedad
   - "baja": la mención es débil o poco específica

==================================================
FORMATO DE RESPUESTA
==================================================

Responde EXCLUSIVAMENTE en JSON ESTRICTO.
No agregues texto fuera del JSON.

Formato obligatorio:

{{
  "category": string,
  "situation": string,
  "confidence": "alta" | "media" | "baja",
  "evidence": string
}}
"""

        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Eres un analista experto en cobranzas."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )

        raw_content = response.choices[0].message.content or ""
        #print(raw_content)

        clean_text = raw_content.replace("```json", "").replace("```", "").strip()

        start = clean_text.find("{")
        end = clean_text.rfind("}")

        json_str = clean_text[start:end + 1]

        result = json.loads(json_str)

        return AIResponse(
            name="motivo_no_pago",
            result=result,
            reasoning=result.get("evidence", "")
        )

    # =========================================================
    # EJECUTIVO – PROMESA DE PAGO
    # =========================================================
    def evaluate_promesa_pago(self, transcript_text: str) -> dict:

        prompt = f"""
Eres un EVALUADOR EXPERTO en auditoría de llamadas de COBRANZA FINANCIERA.

Tu tarea es evaluar una llamada clasificada como:
PROMESA DE PAGO

Debes evaluar de forma OBJETIVA, LITERAL y ESTRICTA
según la siguiente PAUTA OFICIAL.

Evalúa únicamente lo que el EJECUTIVO expresa explícitamente.
No infieras, no supongas, no completes información faltante.

==================================================
COMPETENCIA 1: CAPACIDAD DE NEGOCIACIÓN
==================================================

ATRIBUTO: REALIZA COMPROMISO DE PAGO

CRITERIOS:

- CUMPLE (COMPROMISO CERRADO):
  - El ejecutivo deja un compromiso de pago CLARO y CERRADO
  - Indica explícitamente un día, una fecha o un plazo concreto
  - Ejemplos válidos:
    - “El viernes 12”
    - “Mañana por la tarde”
    - “Dentro de las próximas 48 horas”

- NO CUMPLE (COMPROMISO ABIERTO):
  - No hay compromiso de pago
  - El compromiso es ambiguo o indefinido
  - Ejemplos no válidos:
    - “En la semana”
    - “Cuando pueda”
    - “Más adelante”
    - “Lo antes posible”

IMPORTANTE:
Si NO hay fecha, día o plazo concreto → NO CUMPLE.

==================================================
COMPETENCIA 2: CONOCIMIENTO DE CARTERA ASIGNADA
==================================================

Evalúa SOLO la información entregada por el EJECUTIVO.

--------------------------------------------------
1) INFORMA MONTO DE LA DEUDA
--------------------------------------------------
- CUMPLE:
  - El ejecutivo informa explícitamente el MONTO TOTAL adeudado
  - Ejemplos: “253.000 pesos”, “el monto es 354.500”
- NO CUMPLE:
  - No menciona el monto
  - El monto es ambiguo o incompleto

--------------------------------------------------
2) INFORMA MEDIOS DE PAGO / LUGARES DE PAGO
--------------------------------------------------
- CUMPLE:
  - El ejecutivo informa al menos un medio o lugar de pago
  - Ejemplos:
    - Pago en línea
    - Aplicación Naranja X
    - Débito en cuenta
- NO CUMPLE:
  - No informa cómo ni dónde pagar

--------------------------------------------------
3) OFRECE ALTERNATIVAS DE PAGO
--------------------------------------------------
- CUMPLE:
  - El ejecutivo ofrece AL MENOS UNA alternativa de pago
  - Ejemplos:
    - Cancelar deuda total
    - Abonar un pago mínimo
    - Refinanciación
    - Pago parcial
- NO CUMPLE:
  - No ofrece alternativas
  - Solo exige el pago sin opciones

--------------------------------------------------
CONVERSACIÓN A EVALUAR
--------------------------------------------------
\"\"\"
{transcript_text}
\"\"\"

--------------------------------------------------
FORMATO DE RESPUESTA
--------------------------------------------------

Responde EXCLUSIVAMENTE en JSON ESTRICTO.
No agregues texto fuera del JSON.

En cada "detalle" explica brevemente
por qué CUMPLE o NO CUMPLE, citando la conversación.

FORMATO OBLIGATORIO:

{{
  "tipo_llamada": "promesa_de_pago",
  "capacidad_negociacion": {{
    "compromiso_pago": {{
      "cumple": boolean,
      "detalle": string
    }}
  }},
  "conocimiento_cartera": {{
    "informa_monto": {{
      "cumple": boolean,
      "detalle": string
    }},
    "informa_medios_pago": {{
      "cumple": boolean,
      "detalle": string
    }},
    "alternativas_pago": {{
      "cumple": boolean,
      "detalle": string
    }}
  }},
  "resumen_general": string
}}
"""

        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Eres un evaluador experto en cobranzas."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )

        raw_content = response.choices[0].message.content or ""

        #print(raw_content)

        clean_text = raw_content.replace("```json", "").replace("```", "").strip()

        start = clean_text.find("{")
        end = clean_text.rfind("}")

        json_str = clean_text[start:end + 1]

        result = json.loads(json_str)

        return AIResponse(
            name="promesa_pago",
            result=result,
            reasoning=result.get("evidence", "")
        )

    # =========================================================
    # EJECUTIVO – DIFICULTAD DE PAGO
    # =========================================================
    def evaluate_dificultad_pago(self, transcript_text: str) -> dict:

        prompt = f"""
Eres un EVALUADOR EXPERTO en auditoría de llamadas de COBRANZA FINANCIERA.

Tu tarea es evaluar una llamada clasificada como:
DIFICULTAD DE PAGO

Debes evaluar de forma OBJETIVA, LITERAL y ESTRICTA
según la siguiente PAUTA OFICIAL.

==================================================
COMPETENCIA: CONOCIMIENTO DE CARTERA ASIGNADA
==================================================

Evalúa SOLO lo que el EJECUTIVO dice explícitamente.
No infieras, no supongas, no completes información faltante.

--------------------------------------------------
ATRIBUTOS Y CRITERIOS
--------------------------------------------------

1) INFORMA MONTO DE LA DEUDA
- CUMPLE:
  - El ejecutivo menciona explícitamente el MONTO TOTAL adeudado
  - Ejemplos válidos: “el monto es 167.200 pesos”, “debe 253 mil”
- NO CUMPLE:
  - No menciona ningún monto
  - Menciona montos ambiguos o incompletos

2) INFORMA MEDIOS DE PAGO / LUGARES DE PAGO
- CUMPLE:
  - El ejecutivo informa al menos un medio o lugar de pago
  - Ejemplos: aplicación Naranja X, pago en línea, débito en cuenta
- NO CUMPLE:
  - No menciona cómo ni dónde pagar

3) OFRECE ALTERNATIVAS DE PAGO
- CUMPLE:
  - El ejecutivo ofrece AL MENOS UNA alternativa de pago
  - Ejemplos:
    - Cancelar deuda total
    - Pago mínimo
    - Refinanciación
    - Pago parcial / entrega y cuotas
- NO CUMPLE:
  - No ofrece ninguna alternativa
  - Solo exige pago sin opciones

4) MOTIVO DE NO PAGO
- CUMPLE:
  - El ejecutivo PREGUNTA explícitamente el motivo por el cual el cliente no puede pagar
  - Ejemplos:
    - “¿Cuál es el motivo por el cual no pudo pagar?”
    - “¿Qué situación le impidió abonar?”
- NO CUMPLE:
  - El ejecutivo no pregunta el motivo
  - El motivo surge espontáneamente del cliente SIN pregunta previa

--------------------------------------------------
CONVERSACIÓN A EVALUAR
--------------------------------------------------
\"\"\"
{transcript_text}
\"\"\"

--------------------------------------------------
FORMATO DE RESPUESTA
--------------------------------------------------

Responde EXCLUSIVAMENTE en JSON ESTRICTO.
No agregues texto explicativo fuera del JSON.

El campo "detalle" debe justificar brevemente
por qué CUMPLE o NO CUMPLE, citando la conversación.

FORMATO OBLIGATORIO:

{{
  "tipo_llamada": "dificultad_de_pago",
  "conocimiento_cartera": {{
    "informa_monto": {{
      "cumple": boolean,
      "detalle": string
    }},
    "informa_medios_pago": {{
      "cumple": boolean,
      "detalle": string
    }},
    "alternativas_pago": {{
      "cumple": boolean,
      "detalle": string
    }},
    "motivo_no_pago": {{
      "cumple": boolean,
      "detalle": string
    }}
  }},
  "resumen_general": string
}}
"""

        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Eres un evaluador experto en cobranzas."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )

        raw_content = response.choices[0].message.content or ""

        #print(raw_content)

        clean_text = raw_content.replace("```json", "").replace("```", "").strip()

        start = clean_text.find("{")
        end = clean_text.rfind("}")

        json_str = clean_text[start:end + 1]

        result = json.loads(json_str)

        return AIResponse(
            name="dificultad_pago",
            result=result,
            reasoning=result.get("evidence", "")
        )

    # =========================================================
    # PIPELINE FINAL
    # =========================================================
    def generate_text(self, file: File) -> dict:
        """
        Pipeline completo con selección automática de pauta
        según nombre del audio.
        """

        audio_name = Path(file.filename).name.lower()

        # 1. Transcripción
        transcript = self.transcribe_audio(file.filename)

        # 2. Persistir transcripción
        out_dir = Path("app/resources/transcriptions")
        out_dir.mkdir(parents=True, exist_ok=True)

        transcript_path = out_dir / f"{Path(file.filename).stem}.json"
        with open(transcript_path, "w", encoding="utf-8") as f:
            json.dump(transcript, f, ensure_ascii=False, indent=2)

        transcript_text = " ".join(t["content"] for t in transcript)
        client_text = transcript_text

        # 3. Evaluación cliente
        catalog = json.load(open("app/resources/motivos_no_pago.json", encoding="utf-8"))
        cliente_eval = self.evaluate_motivo_no_pago(client_text, catalog)

        # 4. Evaluación ejecutivo (según tipo)
        if "promesa-de-pago" in audio_name:
            ejecutivo_eval = self.evaluate_promesa_pago(transcript_text)
        elif "dificultad-de-pago" in audio_name:
            ejecutivo_eval = self.evaluate_dificultad_pago(transcript_text)
        else:
            raise ValueError("No se puede determinar el tipo de llamada por el nombre del audio.")

        # 5. Resultado final
        return {
            "audio": audio_name,
            "transcription": transcript,
            "evaluations": {
                "cliente": cliente_eval.result,
                "ejecutivo": ejecutivo_eval.result
            }
        }
