# EFES P4 — Core Affect & Mood Dynamics v1

**Implementación:** HEA 1.10.0  
**Algoritmos:** efes-core-affect-projector-v1 y efes-mood-dynamics-v1  
**Estado:** implementados como componentes independientes; runtime integration diferida  
**Datos de prueba:** sintéticos

## 1. Decisión conceptual

P4 separa tres objetos:

1. Core Affect State: estado dimensional continuo, expresado mediante valencia y activación.
2. EmotionEpisode: episodio asociado a un acontecimiento y a sus componentes (P2).
3. MoodState: estado dimensional de fondo, actualizado gradualmente y con dinámica temporal propia.

Esta separación sigue la distinción conceptual entre afecto nuclear, episodios atribuidos a un acontecimiento y afecto difuso asociado a estados de ánimo propuesta en la literatura. La terminología y sus límites continúan en debate; P4 adopta una convención de ingeniería, no una afirmación sobre experiencia subjetiva. Russell (2003) describe el afecto nuclear mediante las dimensiones de sentirse bien/mal y energizado/desenergizado; Fox et al. (2018) advierten que las definiciones y duraciones típicas son propuestas orientativas, no reglas universales.

## 2. CoreAffectState

El estado contiene dos ejes y no reutiliza la dominancia del vector legado:

| Eje | Intervalo | Interpretación del contrato |
|---|---:|---|
| valence | [-1, 1] | eje evaluativo negativo–positivo |
| arousal | [0, 1] | eje de activación baja–alta |

Cada eje lleva EvidenceStatus, confidence opcional y provenance. UNKNOWN exige valor y confianza nulos y procedencia vacía. No equivale a cero.

AffectAxisValue valida las escalas por eje. CoreAffectState conserva event_id, hora de observación, ID de estado y versión algorítmica.

El antiguo AffectVector conserva valence, arousal y dominance por compatibilidad. P4 no migra ni borra ese tercer campo.

## 3. CoreAffectProjector

El proyector transforma un AppraisalProfile en CoreAffectState usando parámetros explícitos.

### Configuración

CoreAffectProjectionConfig contiene:
- projection_id y version;
- especificación de valencia;
- especificación de activación;
- algorithm_version.

Cada AffectProjectionAxisSpec contiene:
- eje de destino;
- bias;
- mapa de pesos por nombre de dimensión.

No existe una configuración psicológica universal incorporada. El proyecto debe suministrar y versionar sus propios parámetros, que son una hipótesis de ingeniería hasta que exista evaluación empírica apropiada.

### Fórmula

Para cada dimensión numérica x con escala declarada [min, max], primero se normaliza:

~~~text
x_norm = 2 * ((x - min) / (max - min)) - 1
~~~

Para cada eje:

~~~text
score = bias + sum(weight_i * x_norm_i)
~~~

El score de valencia se limita a [-1, 1]; el de activación a [0, 1].

Se requiere que todas las dimensiones configuradas estén presentes, sean conocidas y sean numéricas. Si una entrada falta, está UNKNOWN o no tiene escala numérica, el eje correspondiente permanece UNKNOWN y recibe un diagnóstico. No se rellena una entrada con cero.

La salida es DERIVED cuando las entradas conocidas no incluyen una inferencia. Si cualquier entrada de ese eje es INFERRED, la salida se conserva como INFERRED; el proyector no puede aumentar el nivel epistemológico de la fuente. confidence de salida permanece None porque aún no existe una calibración validada de esta proyección.

La procedencia incluye el ID del AppraisalProfile y las referencias de cada dimensión utilizada.

## 4. MoodDynamicsConfig y MoodState

MoodDynamicsConfig exige una configuración explícita:
- baseline_valence;
- baseline_arousal;
- constante temporal de valencia;
- constante temporal de activación;
- límite máximo de intervalo;
- ID y versión de configuración.

No se asigna un baseline "natural" ni se usan duraciones humanas por defecto. Los parámetros describen exclusivamente el comportamiento del filtro de software.

MoodState contiene:
- mood_id;
- valencia y activación actuales;
- baseline asociado;
- ID y versión exactos de configuración;
- updated_at y revision;
- historial acotado de event IDs fuente;
- versión de algoritmo y esquema.

Un estado solo puede actualizarse con la misma configuración con la que fue creado. Cambiar parámetros requiere crear una configuración versionada y una migración explícita.

## 5. Dinámica de actualización

MoodDynamics usa un filtro exponencial de primer orden independiente para cada eje:

~~~text
alpha = 1 - exp(-elapsed_seconds / time_constant)
new_value = old_value + alpha * (observation - old_value)
~~~

La constante temporal es independiente para valencia y activación. El cálculo es determinista para iguales entradas, estado inicial y configuración.

Cuando llega una observación:
- se actualiza cada eje conocido;
- un eje UNKNOWN se omite y mantiene su valor anterior;
- una observación con ambos ejes UNKNOWN no cambia el estado;
- no se pondera confidence como si estuviera calibrada;
- una observación antigua o futura se rechaza;
- el intervalo debe ser positivo y respetar max_elapsed_seconds.

MoodDynamics.decay() es una operación explícita que mueve el estado hacia el baseline configurado usando las mismas constantes. No hay timer, hilo, daemon ni ejecución autónoma. El Host o el módulo que lo posea decide cuándo invocarlo.

## 6. Ejemplo de configuración

~~~python
from hea.efes import (
    AffectAxisKind,
    AffectProjectionAxisSpec,
    CoreAffectProjectionConfig,
    CoreAffectProjector,
    MoodDynamics,
    MoodDynamicsConfig,
)

projection = CoreAffectProjectionConfig(
    projection_id="projector:experiment-01",
    version="1",
    valence=AffectProjectionAxisSpec(
        AffectAxisKind.VALENCE,
        bias=0.0,
        weights={"goal_congruence": 0.7, "goal_relevance": 0.2},
    ),
    arousal=AffectProjectionAxisSpec(
        AffectAxisKind.AROUSAL,
        bias=0.4,
        weights={"novelty": 0.2},
    ),
)

mood_config = MoodDynamicsConfig(
    config_id="mood:experiment-01",
    version="1",
    baseline_valence=0.0,
    baseline_arousal=0.2,
    valence_time_constant_seconds=600.0,
    arousal_time_constant_seconds=900.0,
)

projector = CoreAffectProjector(projection)
mood_engine = MoodDynamics(mood_config)
~~~

Los números son solo una demostración de configuración, no parámetros recomendados ni tiempos humanos validados.

## 7. Separación respecto al motor legado

P4 añade:
- CORE_AFFECT_ALGORITHM_VERSION: efes-core-affect-v1;
- CoreAffectProjector;
- MoodDynamicsConfig;
- MoodDynamics;
- MoodState.

No reemplaza:
- AffectEngine;
- AffectVector;
- AppraisalInput;
- AppraisalResult;
- efes-affect-v1.

No existe una conversión automática entre el vector legado y CoreAffectState. dominance permanece únicamente en la interfaz heredada y en la información de appraisal/control pertinente.

## 8. Límites

- Los pesos del proyector no están calibrados con datos humanos.
- MoodState es una dinámica numérica de fondo; no demuestra que HEA experimente un estado de ánimo.
- Las constantes temporales son configurables y no copian duraciones humanas típicas.
- confidence no se usa como multiplicador ni se interpreta como probabilidad calibrada.
- P4 no crea episodios, etiquetas emocionales, motivación, disposiciones o regulación autónoma.
- No hay persistencia ni integración automática con memoria, LLM, GS, avatar, ACP o Host.
- No se ejecutan acciones y no se otorgan permisos.

## 9. Referencias conceptuales

- Russell, J. A. (2003). Core affect and the psychological construction of emotion. Psychological Review, 110(1), 145–172. https://doi.org/10.1037/0033-295X.110.1.145
- Russell, J. A. & Barrett, L. F. (1999). Core affect, prototypical emotional episodes, and other things called emotion: dissecting the elephant. Journal of Personality and Social Psychology, 76(5), 805–819. https://doi.org/10.1037/0022-3514.76.5.805
- Fox, E. et al. (2018). Perspectives from affective science on understanding the nature of emotion. Brain and Neuroscience Advances. https://doi.org/10.1177/2398212818812628

Estas referencias orientan la terminología y la distinción conceptual. No validan los coeficientes, escalas, filtros ni constantes temporales implementados en HEA.

## 10. Pruebas

Archivos:
- tests/test_efes_affect.py
- tests/test_efes_projection.py
- tests/test_efes_mood.py

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_affect.py' -v
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_projection.py' -v
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_mood.py' -v
~~~

Las pruebas usan perfiles y observaciones sintéticas. Su aprobación verifica contratos y dinámica numérica bajo configuraciones definidas; no prueba validez psicológica.
