"""CA-03.3 y CA-03.9: asunto y cuerpo de los correos, en texto plano y en español."""

import pytest

from notificador.datos import Corte
from notificador.textos import correo_confirmacion, correo_corte, lugar

ENLACE_CONFIRMAR = "https://cortes.ejemplo.com/confirmar?token=abc.def"
ENLACE_BAJA = "https://cortes.ejemplo.com/baja?token=ghi.jkl"


def corte(**cambios) -> Corte:
    datos = {
        "corte_id": "01JD0000000000000000000000",
        "servicio": "agua",
        "barrios": ["san-fernando", "el-ingenio"],
        # 8:00 a. m. a 2:00 p. m. del 3 de diciembre en hora de Colombia.
        "inicio": "2026-12-03T13:00:00Z",
        "fin": "2026-12-03T19:00:00Z",
        "descripcion": "Mantenimiento de la red de acueducto.",
        "estado": "programado",
        "fuente_url": "https://www.emcali.com.co/anuncio",
    }
    datos.update(cambios)
    return Corte(**datos)


# --- Confirmación (CA-03.3) ---


def test_ca_03_3_correo_de_confirmacion():
    """CA-03.3: asunto, barrios, enlace con su vigencia y línea de "si no fuiste tú"."""
    asunto, texto = correo_confirmacion(["San Fernando", "El Ingenio"], ENLACE_CONFIRMAR)

    assert asunto == "Confirma tu suscripción a AvisaCorte"
    assert texto == (
        "Hola:\n"
        "\n"
        "Pediste recibir en este correo los avisos de cortes programados de agua y energía "
        "de estos barrios de Cali:\n"
        "\n"
        "- San Fernando\n"
        "- El Ingenio\n"
        "\n"
        "Para confirmar la suscripción, abre este enlace en las próximas 48 horas:\n"
        "https://cortes.ejemplo.com/confirmar?token=abc.def\n"
        "\n"
        "Si no pediste esta suscripción, ignora este correo: no recibirás avisos.\n"
        "\n"
        "AvisaCorte\n"
    )


# --- Lugar del asunto (CA-03.9) ---


@pytest.mark.parametrize(
    ("nombres", "esperado"),
    [
        (["San Fernando"], "San Fernando"),
        (["San Fernando", "El Ingenio"], "San Fernando y El Ingenio"),
        (["San Fernando", "El Ingenio", "Alameda"], "San Fernando y 2 barrios más"),
        (["San Fernando", "B", "C", "D", "E"], "San Fernando y 4 barrios más"),
    ],
)
def test_ca_03_9_lugar_del_asunto(nombres, esperado):
    """CA-03.9: con uno o dos barrios se nombran; con tres o más, el primero y cuántos más."""
    assert lugar(nombres) == esperado


# --- Asuntos (CA-03.9) ---


@pytest.mark.parametrize(
    ("plantilla", "esperado"),
    [
        ("aviso", "Corte de agua en San Fernando el 3 de diciembre"),
        ("recordatorio", "Recordatorio: corte de agua en San Fernando el 3 de diciembre"),
        ("cancelacion", "Cancelado: corte de agua en San Fernando el 3 de diciembre"),
    ],
)
def test_ca_03_9_asunto_por_plantilla(plantilla, esperado):
    """CA-03.9: asunto de aviso, recordatorio y cancelación."""
    asunto, _ = correo_corte(
        plantilla, corte(barrios=["san-fernando"]), ["San Fernando"], ENLACE_BAJA
    )
    assert asunto == esperado


def test_ca_03_9_asunto_con_energia_y_varios_barrios():
    """CA-03.9: `energia` se escribe "energía" y el asunto cuenta los barrios restantes."""
    nombres = ["San Fernando", "El Ingenio", "Alameda", "Champagnat", "Tejares"]
    asunto, _ = correo_corte("aviso", corte(servicio="energia"), nombres, ENLACE_BAJA)
    assert asunto == "Corte de energía en San Fernando y 4 barrios más el 3 de diciembre"


def test_ca_03_9_fecha_del_asunto_en_hora_de_colombia():
    """CA-03.9: un corte del 31 de diciembre a las 20:00 (1 de enero en UTC) dice ese día."""
    asunto, _ = correo_corte(
        "aviso",
        corte(inicio="2027-01-01T01:00:00Z", fin="2027-01-01T05:00:00Z"),
        ["San Fernando"],
        ENLACE_BAJA,
    )
    assert asunto.endswith("el 31 de diciembre")


# --- Cuerpo (CA-03.9) ---


def test_ca_03_9_cuerpo_del_aviso():
    """CA-03.9: servicio, barrios, horario de Colombia, descripción, fuente y enlace de baja."""
    _, texto = correo_corte("aviso", corte(), ["San Fernando", "El Ingenio"], ENLACE_BAJA)

    assert texto == (
        "Hola:\n"
        "\n"
        "Habrá un corte programado de agua en estos barrios de Cali:\n"
        "\n"
        "- San Fernando\n"
        "- El Ingenio\n"
        "\n"
        "Desde: 3 de diciembre de 2026, 8:00 a. m.\n"
        "Hasta: 3 de diciembre de 2026, 2:00 p. m.\n"
        "(hora de Colombia)\n"
        "\n"
        "Mantenimiento de la red de acueducto.\n"
        "\n"
        "Anuncio original: https://www.emcali.com.co/anuncio\n"
        "\n"
        "Para dejar de recibir estos avisos, abre este enlace:\n"
        "https://cortes.ejemplo.com/baja?token=ghi.jkl\n"
        "\n"
        "AvisaCorte\n"
    )


def test_ca_03_9_sin_fuente_no_hay_linea_de_anuncio():
    """CA-03.9: el enlace a la fuente solo aparece si el corte tiene `fuente_url`."""
    _, texto = correo_corte("aviso", corte(fuente_url=None), ["San Fernando"], ENLACE_BAJA)
    assert "Anuncio original" not in texto
    assert "\n\n\n" not in texto


@pytest.mark.parametrize(
    ("plantilla", "entrada"),
    [
        (
            "recordatorio",
            "Recuerda: se acerca un corte programado de energía en estos barrios de Cali:",
        ),
        ("cancelacion", "Se canceló el corte programado de energía en estos barrios de Cali:"),
    ],
)
def test_ca_03_9_recordatorio_y_cancelacion_tienen_el_mismo_contenido(plantilla, entrada):
    """CA-03.9: recordatorio y cancelación llevan barrios, horario, descripción, fuente y baja."""
    _, texto = correo_corte(plantilla, corte(servicio="energia"), ["San Fernando"], ENLACE_BAJA)

    assert entrada in texto
    for parte in (
        "- San Fernando",
        "Desde: 3 de diciembre de 2026, 8:00 a. m.",
        "Hasta: 3 de diciembre de 2026, 2:00 p. m.",
        "Mantenimiento de la red de acueducto.",
        "Anuncio original: https://www.emcali.com.co/anuncio",
        ENLACE_BAJA,
    ):
        assert parte in texto
