# Lo que cuesta de verdad un fine-tune de Qwen3-8B en SageMaker

46.08 USD, 17.66 horas de GPU y seis jobs. Eso costó llevar un clasificador de autoría de texto desde un Qwen3-4B con LoRA hasta un Qwen3-8B recortado que terminó con 0.577 de balanced accuracy en el tablero público de [Name That LLM](https://www.kaggle.com/competitions/name-that-llm). Todo lo pagaron créditos de AWS, pero el número bruto es el que importa cuando los créditos se acaban. Esto es lo que salió de Cost Explorer el 22 de diciembre de 2026, job por job, y lo que haría distinto la próxima vez.

## El problema en una línea

Dado un párrafo, decir cuál de 18 modelos de lenguaje lo escribió. Entrenamiento: 2,699 pasajes de 150 prompts. Prueba: unos 4,000 pasajes de prompts que no están en el entrenamiento. La métrica es balanced accuracy. El salto de un TF-IDF (0.339) a algo competitivo pasaba por un decoder fine-tuneado sobre el open pool de la comunidad, y eso ya no cabía en la GPU gratuita de Kaggle ni en una Mac que quería mantener libre.

## Por qué SageMaker y no EC2

La cuota de GPU en EC2 de la cuenta era cero. Pedirla toma días y no había días. La cuota de entrenamiento de SageMaker, en cambio, permitía una instancia `ml.g6e.xlarge` (una NVIDIA L40S de 48 GB). Esa fue la puerta de entrada: un Training Job creado con `boto3` (el SDK v3 de `sagemaker` ya no trae los estimadores clásicos), imagen Hugging Face PyTorch DLC con transformers 4.55, datos en S3 y el adaptador de vuelta a Kaggle como dataset.

## Los seis jobs

| Job | Fecha | Modo | Horas facturadas | Resultado |
|---|---|---|---|---|
| `ntl-qwen3-4b-lora` | 18 dic | Bajo demanda | 5.20 | v4: Qwen3-4B-Base + LoRA r16, 8,000 pasos. Fold 0 0.5074, público 0.535 |
| `ntl-qwen3-4b-lora` (s2) | 18 dic | Bajo demanda | 0.50 | v4, etapa 2: 400 pasos sobre las filas oficiales |
| `ntl-qwen3-8b-cls` | 19 dic | Spot | 5.57 | v6: Qwen3-8B-Base a 24 capas + cabeza de clasificación. OOF 0.639; como v6b, público 0.577 (**final**) |
| Job fallido | 19 dic | Spot | 0.10 | Falló a los minutos. Seis minutos facturados |
| v7, corrida 1 | 20 dic | Spot | 5.94 | 1.25 épocas en el pool, 2 en las oficiales. Fold 0 0.613 contra 0.628 de v6. Descartado |
| v7, corrida 2 | 20 dic | Spot | 0.35 | Solo etapa 2, 3 épocas, desde el checkpoint de etapa 1. Fold 0 0.606. Descartado |

Total: 5.70 h bajo demanda y 11.96 h spot. Dos terceras partes del tiempo de GPU fueron spot.

![Horas facturadas por job, bajo demanda contra spot](charts/horas-por-job.svg)

## Lo que costó

| Concepto | USD |
|---|---|
| SageMaker, 18 dic | 12.49 |
| SageMaker, 19 dic | 2.39 |
| SageMaker, 20 dic | 14.78 |
| SageMaker, 21 dic | 16.43 |
| **SageMaker, bruto** | **46.08** |
| Otros servicios | 0.37 |
| **Total bruto** | **46.45** |
| Cubierto por créditos | 46.08 |
| **Salido de la tarjeta** | **0.00** |

Fuente: Cost Explorer, 22 dic 2026. Los días suman 46.09 por redondeo; el total que reporta la herramienta es 46.08.

Dos cosas que no se ven a primera vista. Primera: el 21 de diciembre no arrancó ningún job y aun así es el día más caro. Cost Explorer corta por día UTC, y los jobs spot arrancaron de noche hora local; el que cruzó la medianoche repartió su costo en dos días. Segunda: el precio de lista de `ml.g6e.xlarge` en us-east-1 no lo pude verificar en la página oficial de precios de SageMaker (las tarifas por instancia las carga un widget y no aparecen en el texto), así que no doy un porcentaje de ahorro spot. Lo que sí sale de los datos es el **costo efectivo: 46.08 USD / 17.66 h = 2.61 USD por hora de GPU**, mezclando bajo demanda y spot.

![Costo de SageMaker por día](charts/costo-por-dia.svg)

## Lo que salió mal

**fp16 desbordaba.** El modelo truncado a 24 capas producía logits no finitos en fp16. La corrección fue bf16 con la ruta LoRA en fp32, tanto en entrenamiento como en la inferencia en la T4 de Kaggle. Si entrenas en bf16, infiere en bf16; no asumas que fp16 es intercambiable.

**Spot hace esperar.** En v7 el job estuvo unos 45 minutos esperando capacidad antes de arrancar. Esa espera no se factura, pero bloquea la tarde. Con checkpoints en S3 (`CheckpointConfig` y un script que reanuda desde `/opt/ml/checkpoints`) una interrupción no tira el trabajo; la segunda corrida de v7 reutilizó la etapa 1 ya entrenada y costó 0.35 h en vez de 6.

**v7 no mejoró.** Más épocas sobre 120 prompts de entrenamiento sobreajustan: 0.613 y 0.606 contra 0.628 de v6 en el mismo fold. Seis horas de GPU para confirmar que la versión anterior ya estaba en el techo.

**Un job fallido.** 0.10 h facturadas. Barato, pero es el recordatorio de que un error de configuración cuesta lo mismo que seis minutos de L40S.

## Lo que sí salió

v6b (el clasificador 8B más una asignación de un autor por grupo de prompt con el algoritmo húngaro) quedó como entrega final con 0.577 público. v8, una mezcla geométrica de v6b con el TF-IDF (peso 0.85), da 0.6457 OOF local antes de la agrupación y 0.808 después con grupos completos, pero la ganancia es del tamaño del ruido entre local y público, así que quedó como candidato y no se envió.

## Cinco lecciones

1. **Presupuesta en bruto, no en créditos.** Los 46.08 USD fueron gratis esta vez. El mes que los créditos no existan, la misma semana cuesta lo mismo. Anota siempre el número bruto.
2. **Spot solo con checkpoints.** Sin reanudación, una interrupción a la hora cinco te devuelve a cero y pagas las cinco horas. Con reanudación, spot es la opción por defecto y la espera de capacidad es el único precio real.
3. **Mide el fold 0 antes de escalar.** v7 habría costado 0.35 h si la primera corrida hubiera sido corta y sobre un solo fold. Primero la señal, luego las épocas.
4. **Pide cuotas antes de necesitarlas.** La cuota de EC2 en cero no se resolvió; se rodeó. Abre los tickets de cuota el día que empiezas el proyecto, no el día que quieres entrenar.
5. **Costo por experimento, no por mes.** Cost Explorer por día no separa v4 de v6 ni de v7. Etiqueta cada job (`Tags` en `CreateTrainingJob`) o guarda `BillableTimeInSeconds` al terminar. Así "¿cuánto costó v7?" tiene respuesta en vez de una estimación.

## El código y los números

El write-up completo, con las 16 gráficas y todo el camino de v1 a v6b, está público en Kaggle: [Name That LLM: Qwen3-8B classifier + prompt groups](https://www.kaggle.com/code/ajuarez93/name-that-llm-qwen3-8b-classifier-prompt-groups). Cada cifra de este artículo está en `docs/post-costo-finetune-qwen3-8b.json` del repo, con su fuente y su fecha de consulta.
