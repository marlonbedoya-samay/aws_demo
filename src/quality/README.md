# review_resting_quality_light

Evalúa la calidad de un segmento de reposo (respiración en quietud) capturado
por el acelerómetro, ya proyectado y filtrado en banda respiratoria (ver
`acc_perpendicular_projection`). Devuelve un score entre 0 y 1 que resume qué
tan confiable es ese segmento para estimar respiratory rate u otras métricas
derivadas.

Archivo: [review_resting_quality_light.py](review_resting_quality_light.py)

## Firma

```python
review_resting_quality_light(resting_segment, fs) -> dict
```

- `resting_segment`: array 1D con la señal de reposo (proyección perpendicular
  del acelerómetro, ya filtrada en banda respiratoria).
- `fs`: frecuencia de muestreo en Hz.

Devuelve un diccionario:

```python
{
    "score": 0.767,       # score global, 0-1
    "details": {
        "snr": {...},
        "stability": {...},
        "cycles": {...},
    },
}
```

Si el segmento es demasiado corto (menos de 4 segundos) o contiene valores no
finitos, retorna directamente `{"score": 0.0, "details": {"error": ...}}` sin
calcular nada más.

## Los tres criterios

El score global es un promedio ponderado de tres sub-scores, cada uno en
0-1:

| Criterio | Peso | Qué mide |
| :--- | :--- | :--- |
| `snr` | 0.40 | Qué tan por encima del ruido de fondo está el pico respiratorio dominante. |
| `stability` | 0.30 | Si la frecuencia dominante y el rango dinámico se mantienen consistentes entre los tres tercios del segmento. |
| `cycles` | 0.30 | Si hay al menos 3 ciclos respiratorios completos detectados. |

### 1. SNR del rate (`snr`)

Calcula el espectro de potencia con Welch (ventana de 15 s, 85% de
solapamiento) y busca el pico dominante dentro de la banda plausible de
respiratory rate en reposo (0.10-0.60 Hz, ~6-36 rpm). El SNR en dB compara la
potencia de ese pico (± 1 bin) contra el resto de la banda 0.10-1.00 Hz. Un
SNR de 2 dB da score 0, un SNR de 9 dB o más da score 1.

### 2. Estabilidad (`stability`)

Divide el segmento en tres tercios y calcula, para cada uno, la frecuencia
dominante y el rango dinámico robusto (percentil 95 - percentil 5). Compara
la variación (coeficiente de variación, CV) de ambas métricas entre tercios:
un CV de frecuencia ≥ 30% o un CV de rango dinámico ≥ 60% llevan su
sub-score a 0. El sub-score de estabilidad combina ambos, con más peso en
frecuencia (0.6) que en amplitud (0.4).

### 3. Ciclos respiratorios (`cycles`)

Cuenta picos en la señal completa (`find_peaks`, con distancia mínima acorde
a 36 rpm y prominencia relativa a la desviación estándar de la señal). El
score crece linealmente hasta saturar en 1.0 al llegar a 3 picos.

**Limitación conocida:** la prominencia usada en `find_peaks` es relativa a
la desviación estándar de la propia señal, así que este criterio se satura
en 1.0 incluso para ruido puro sin patrón respiratorio real (cualquier señal
con algo de varianza produce suficientes picos "prominentes"). En la
práctica, esto significa que el criterio que realmente distingue una señal
mala es `snr` (y en menor medida `stability`), no `cycles`.

## Score global

```python
score = 0.40 * score_snr + 0.30 * score_stability + 0.30 * score_cycles
```

## Uso

```python
from src.quality.review_resting_quality_light import review_resting_quality_light

result = review_resting_quality_light(resting_segment, fs)

print(result["score"])              # 0.767
print(result["details"]["snr"])     # {'score': 0.489, 'snr_db': 5.42, ...}
```

Ejemplo con datos reales del pipeline (como en `notebooks/test_quality.ipynb`):

```python
from src.fvc_auto_segmenter_module.src.acc_perpendicular_projection import acc_perpendicular_projection
from src.quality.review_resting_quality_light import review_resting_quality_light

z_perpendicular = acc_perpendicular_projection(acc, fs, low_cutoff=0.08, high_cutoff=2)
resting_segment = z_perpendicular[:int(25 * fs)]

result = review_resting_quality_light(resting_segment, fs)
```

## Test y ejemplos visuales

[test_review_resting_quality_light.py](test_review_resting_quality_light.py)
corre la función sobre 4 señales sintéticas de calidad decreciente (30 s a
50 Hz, respiración simulada a ~13-16 rpm con niveles crecientes de ruido y
artefactos) y guarda un PNG por caso en `test_outputs/` con la señal y los
resultados superpuestos.

```bash
python src/quality/test_review_resting_quality_light.py
```

Resultados obtenidos con las señales incluidas en el test (seeds fijos, por
lo tanto reproducibles):

| Caso | Descripción de la señal sintética | score | snr | stability | cycles |
| :--- | :--- | ---: | ---: | ---: | ---: |
| excelente | Sinusoide limpia (~16 rpm), ruido mínimo. | 0.999 | 1.000 | 0.998 | 1.000 |
| buena | Sinusoide real y estable (~13 rpm), ruido de fondo considerable. | 0.988 | 1.000 | 0.960 | 1.000 |
| regular | Igual que "buena" pero con el doble de ruido de fondo (SNR degradado). | 0.767 | 0.489 | 0.905 | 1.000 |
| mala | Sin patrón respiratorio: ruido de fondo + ráfagas de artefacto de movimiento. | 0.412 | 0.000 | 0.375 | 1.000 |

Nótese cómo `cycles` se mantiene en 1.000 en los 4 casos, incluida la señal
"mala" sin respiración real, consistente con la limitación descrita arriba:
el criterio que hace bajar el score en los casos malos es `snr`.
