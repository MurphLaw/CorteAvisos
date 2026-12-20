"""Carga del catálogo de barrios en AWS (F05)."""

import ast
import os
import subprocess
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

import scripts.cargar_barrios as cargar_barrios
import scripts.datos.catalogo as catalogo
import scripts.local.inicializar as inicializar

RAIZ = Path(__file__).resolve().parent.parent
# Archivos que corren en CloudShell: solo biblioteca estándar y boto3, sintaxis de Python 3.9.
ARCHIVOS_CLOUDSHELL = [
    RAIZ / "scripts" / "datos" / "catalogo.py",
    RAIZ / "scripts" / "cargar_barrios.py",
]
PERMITIDOS = {"boto3", "botocore"}
# sys.stdlib_module_names es la de Python 3.12 (la de las pruebas); se quitan los módulos que
# llegaron después de 3.9 y no existen en CloudShell.
POSTERIORES_A_3_9 = {"tomllib"}  # 3.11
BIBLIOTECA_3_9 = sys.stdlib_module_names - POSTERIORES_A_3_9
PROPIOS = {"scripts.datos.catalogo"}
MUESTRA = RAIZ / "tests" / "datos" / "barrios_muestra.csv"
TABLA = "avisacorte-barrios"


def test_ca_05_3_local_y_aws_comparten_la_validacion():
    """CA-05.3: las reglas del CSV son las de inicializar.py porque las dos usan el mismo código."""
    assert inicializar.leer_barrios is catalogo.leer_barrios
    assert inicializar.ErrorCatalogo is catalogo.ErrorCatalogo
    assert inicializar.COLUMNAS is catalogo.COLUMNAS
    assert cargar_barrios.leer_barrios is catalogo.leer_barrios
    assert cargar_barrios.ErrorCatalogo is catalogo.ErrorCatalogo


def modulos_importados(arbol: ast.AST) -> set[str]:
    modulos = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            modulos.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            assert nodo.level == 0, "sin imports relativos: el script se corre como archivo"
            modulos.add(nodo.module)
    return modulos


@pytest.mark.parametrize("archivo", ARCHIVOS_CLOUDSHELL, ids=lambda a: a.name)
def test_ca_05_6_solo_biblioteca_estandar_y_boto3(archivo):
    """CA-05.6: en CloudShell no se instala nada; solo hay biblioteca estándar y boto3."""
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))

    for modulo in modulos_importados(arbol):
        raiz = modulo.split(".")[0]
        assert raiz in BIBLIOTECA_3_9 or raiz in PERMITIDOS or modulo in PROPIOS, modulo


def anotaciones(arbol: ast.AST):
    for nodo in ast.walk(arbol):
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            argumentos = nodo.args
            todos = [
                *argumentos.posonlyargs,
                *argumentos.args,
                *argumentos.kwonlyargs,
                argumentos.vararg,
                argumentos.kwarg,
            ]
            yield from (a.annotation for a in todos if a is not None and a.annotation)
            if nodo.returns:
                yield nodo.returns
        elif isinstance(nodo, ast.AnnAssign):
            yield nodo.annotation


@pytest.mark.parametrize("archivo", ARCHIVOS_CLOUDSHELL, ids=lambda a: a.name)
def test_ca_05_6_sintaxis_de_python_3_9(archivo):
    """CA-05.6: CloudShell trae Python 3.9. `X | None` en una anotación falla al importar en 3.9,
    y ast.parse con feature_version no lo detecta, así que se revisa aparte."""
    arbol = ast.parse(archivo.read_text(encoding="utf-8"), feature_version=(3, 9))

    for anotacion in anotaciones(arbol):
        uniones = [
            n
            for n in ast.walk(anotacion)
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)
        ]
        assert not uniones, f"{archivo.name}:{anotacion.lineno}: unión con | en una anotación"


ENCABEZADO = "barrio_id,codigo_oficial,nombre,comuna,tipo"
VALIDA = "san-fernando-viejo,1910,San Fernando Viejo,19,barrio"


@pytest.fixture
def sin_aws_ni_preguntas(monkeypatch):
    """Falla si el script crea un cliente de AWS. Devuelve una `entrada` que falla si el script
    pregunta algo: se pasa a main(), porque main() toma input al definirse y reemplazar
    builtins.input no tendría efecto."""

    def prohibido(*args, **kwargs):
        raise AssertionError("no debía llegar a AWS ni pedir confirmación")

    monkeypatch.setattr(boto3, "client", prohibido)
    return prohibido


@pytest.mark.parametrize(
    ("contenido", "motivo"),
    [
        ("id,nombre\n", ENCABEZADO),
        (f"{ENCABEZADO}\n{VALIDA}\nsan-fernando-viejo,1911,Otro,19,barrio\n", "Fila 3: .*repetido"),
        (f"{ENCABEZADO}\n,1910,Sin id,19,barrio\n", "Fila 2: barrio_id vacío"),
        (f"{ENCABEZADO}\nSan Fernando,1910,San Fernando,19,barrio\n", "Fila 2: .*no es un slug"),
        (f"{ENCABEZADO}\nel-ingenio,170,El Ingenio,17,barrio\n", "Fila 2: codigo_oficial"),
        (f"{ENCABEZADO}\n{VALIDA}\nel-ingenio,1709,,17,barrio\n", "Fila 3: nombre vacío"),
        (f"{ENCABEZADO}\n{VALIDA}\nel-ingenio,1709,El Ingenio, ,barrio\n", "Fila 3: comuna vacío"),
        (f"{ENCABEZADO}\nel-ingenio,1709,El Ingenio,17,vereda\n", "Fila 2: tipo"),
    ],
    ids=[
        "encabezado",
        "repetido",
        "barrio-id-vacio",
        "no-slug",
        "codigo-oficial",
        "nombre-vacio",
        "comuna-vacia",
        "tipo",
    ],
)
def test_ca_05_3_csv_invalido_termina_con_fila_y_motivo(
    sin_aws_ni_preguntas, tmp_path, contenido, motivo
):
    """CA-05.3: un CSV inválido termina con la fila y el motivo, sin pedir confirmación ni
    conectarse a AWS (y por tanto sin escribir nada)."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(contenido, encoding="utf-8")

    with pytest.raises(SystemExit, match=motivo) as salida:
        cargar_barrios.main([str(csv)], entrada=sin_aws_ni_preguntas)

    # sys.exit con un texto termina con código 1 y escribe el texto en stderr.
    assert isinstance(salida.value.code, str)
    assert salida.value.code.startswith(str(csv))


def test_ca_05_3_corre_como_archivo_desde_cualquier_carpeta(tmp_path):
    """CA-05.3: en CloudShell se corre `python3 scripts/cargar_barrios.py`, no como módulo. El
    import de la validación compartida debe funcionar igual, sin depender de la carpeta actual."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(f"{ENCABEZADO}\nel-ingenio,170,El Ingenio,17,barrio\n", encoding="utf-8")

    resultado = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "cargar_barrios.py"), str(csv)],
        cwd=tmp_path,
        # En Windows el proceso hijo escribiría stderr en cp1252; CloudShell (Linux) usa UTF-8.
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )

    assert resultado.returncode == 1
    assert "Fila 2: codigo_oficial" in resultado.stderr
    assert "Traceback" not in resultado.stderr


def test_ca_05_7_tabla_por_defecto():
    """CA-05.7: sin --tabla, la tabla es avisacorte-barrios."""
    args = cargar_barrios.argumentos(["datos/barrios.csv"])

    assert args.tabla == "avisacorte-barrios"
    assert args.csv == Path("datos/barrios.csv")


def test_ca_05_7_tabla_con_opcion():
    """CA-05.7: --tabla cambia la tabla de destino."""
    args = cargar_barrios.argumentos(["datos/barrios.csv", "--tabla", "avisacorte-barrios-prueba"])

    assert args.tabla == "avisacorte-barrios-prueba"


def test_ca_05_7_la_region_no_es_un_argumento():
    """CA-05.7: la región es siempre us-east-1 (invariante 1); no hay opción para cambiarla."""
    assert cargar_barrios.REGION == "us-east-1"
    with pytest.raises(SystemExit):
        cargar_barrios.argumentos(["datos/barrios.csv", "--region", "sa-east-1"])


class Espia:
    """Envuelve un cliente de DynamoDB y registra cada operación que el script llama."""

    def __init__(self, cliente, operaciones):
        self._cliente = cliente
        self._operaciones = operaciones

    def __getattr__(self, nombre):
        atributo = getattr(self._cliente, nombre)
        if not callable(atributo):
            return atributo

        def registrar(*args, **kwargs):
            self._operaciones.append((nombre, kwargs))
            return atributo(*args, **kwargs)

        return registrar


class Aws:
    """DynamoDB simulado con moto, más lo que el script pidió: regiones y operaciones."""

    def __init__(self, crear_cliente):
        # Las pruebas crean y leen tablas con un cliente sin espía.
        self._crear_cliente = crear_cliente
        self.regiones = []
        self.operaciones = []

    def cliente(self, region="us-east-1"):
        return self._crear_cliente("dynamodb", region_name=region)

    def crear_tabla(self, nombre=TABLA, region="us-east-1"):
        self.cliente(region).create_table(
            TableName=nombre,
            KeySchema=[{"AttributeName": "barrio_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "barrio_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )

    def barrios(self, nombre=TABLA, region="us-east-1"):
        return self.cliente(region).scan(TableName=nombre)["Items"]

    def lotes(self):
        """Número de barrios de cada llamada a batch_write_item."""
        return [
            len(kwargs["RequestItems"][tabla])
            for nombre, kwargs in self.operaciones
            if nombre == "batch_write_item"
            for tabla in kwargs["RequestItems"]
        ]

    def nombres_de_operaciones(self):
        return [nombre for nombre, _ in self.operaciones]


@pytest.fixture
def aws(monkeypatch):
    with mock_aws():
        original = boto3.client
        registro = Aws(original)

        def fabrica(servicio, *args, **kwargs):
            registro.regiones.append(kwargs.get("region_name"))
            return Espia(original(servicio, *args, **kwargs), registro.operaciones)

        monkeypatch.setattr(boto3, "client", fabrica)
        yield registro


def no_preguntar(texto):
    raise AssertionError("no debía pedir confirmación")


def test_ca_05_4_tabla_inexistente_pide_crearla(aws):
    """CA-05.4: sin la tabla, el script pide crearla en S2-04, sin preguntar ni crear nada."""
    with pytest.raises(SystemExit, match="S2-04") as salida:
        cargar_barrios.main([str(MUESTRA)], entrada=no_preguntar)

    assert TABLA in salida.value.code
    assert aws.cliente().list_tables()["TableNames"] == []
    assert aws.nombres_de_operaciones() == ["describe_table"]


def test_ca_05_4_tabla_inexistente_con_otro_nombre(aws):
    """CA-05.4: con --tabla, el mensaje nombra la tabla pedida, aunque exista la de siempre."""
    aws.crear_tabla()

    with pytest.raises(SystemExit, match="avisacorte-barrios-prueba"):
        cargar_barrios.main(
            [str(MUESTRA), "--tabla", "avisacorte-barrios-prueba"], entrada=no_preguntar
        )

    assert aws.cliente().list_tables()["TableNames"] == [TABLA]


def test_ca_05_2_muestra_region_tabla_y_numero_antes_de_preguntar(aws, capsys):
    """CA-05.2: antes de escribir, el script muestra la región, la tabla y cuántos barrios trae
    el CSV, y pide escribir `cargar`."""
    aws.crear_tabla()
    vistos = {}

    def entrada(texto):
        vistos["pantalla"] = capsys.readouterr().out
        vistos["pregunta"] = texto
        return "no"

    with pytest.raises(SystemExit):
        cargar_barrios.main([str(MUESTRA)], entrada=entrada)

    assert "us-east-1" in vistos["pantalla"]
    assert TABLA in vistos["pantalla"]
    assert "3 barrios" in vistos["pantalla"]
    assert "cargar" in vistos["pregunta"]


def sin_respuesta(texto):
    raise EOFError


@pytest.mark.parametrize(
    "entrada",
    [
        lambda texto: "",
        lambda texto: "si",
        lambda texto: "CARGAR",
        lambda texto: "cargar ahora",
        lambda texto: "carga",
        sin_respuesta,
    ],
    ids=["vacia", "si", "mayusculas", "cargar-ahora", "carga", "sin-respuesta"],
)
def test_ca_05_2_sin_cargar_no_escribe(aws, entrada):
    """CA-05.2: con cualquier respuesta distinta de `cargar`, o sin respuesta, no se escribe."""
    aws.crear_tabla()

    with pytest.raises(SystemExit, match="no se escribió nada") as salida:
        cargar_barrios.main([str(MUESTRA)], entrada=entrada)

    assert isinstance(salida.value.code, str)
    assert aws.barrios() == []
    assert aws.nombres_de_operaciones() == ["describe_table"]


def test_ca_05_2_acepta_cargar_con_espacios(aws):
    """CA-05.2: `cargar` con espacios o salto de línea alrededor cuenta como confirmación."""
    aws.crear_tabla()

    cargar_barrios.main([str(MUESTRA)], entrada=lambda texto: "  cargar \n")

    assert len(aws.barrios()) == 3


CATALOGO_REAL = RAIZ / "datos" / "barrios.csv"


def cargar(texto):
    return "cargar"


def barrios_por_id(items):
    return {
        i["barrio_id"]["S"]: (
            i["codigo_oficial"]["S"],
            i["nombre"]["S"],
            i["comuna"]["S"],
            i["tipo"]["S"],
        )
        for i in items
    }


ESPERADO_MUESTRA = {
    "san-fernando-viejo": ("1910", "San Fernando Viejo", "19", "barrio"),
    "el-ingenio": ("1709", "El Ingenio", "17", "barrio"),
    "sector-altos-de-menga": ("0223", "Sector Altos de Menga", "2", "sector"),
}


def test_ca_05_1_carga_la_muestra_con_sus_cinco_campos(aws, capsys):
    """CA-05.1: cada barrio queda con barrio_id, codigo_oficial, nombre, comuna y tipo (como en
    local), y el script termina diciendo cuántos cargó."""
    aws.crear_tabla()

    cargar_barrios.main([str(MUESTRA)], entrada=cargar)

    items = aws.barrios()
    assert barrios_por_id(items) == ESPERADO_MUESTRA
    assert all(set(i) == set(catalogo.COLUMNAS) for i in items)
    assert all(set(v) == {"S"} for i in items for v in i.values())
    assert capsys.readouterr().out.strip().splitlines()[-1] == (
        "Cargados 3 barrios en avisacorte-barrios (us-east-1)"
    )


def test_ca_05_1_carga_el_catalogo_real_en_lotes_de_25(aws, capsys):
    """CA-05.1: el catálogo real (342 barrios) queda completo, en lotes de 25 como máximo."""
    aws.crear_tabla()

    cargar_barrios.main([str(CATALOGO_REAL)], entrada=cargar)

    assert barrios_por_id(aws.barrios()) == {
        b["barrio_id"]: (b["codigo_oficial"], b["nombre"], b["comuna"], b["tipo"])
        for b in catalogo.leer_barrios(CATALOGO_REAL)
    }
    assert len(aws.barrios()) == 342
    assert aws.lotes() == [25] * 13 + [17]
    assert "Cargados 342 barrios" in capsys.readouterr().out


def test_ca_05_4_solo_describe_y_escribe(aws):
    """CA-05.4: una carga completa solo consulta la tabla y escribe barrios; nunca crea, cambia
    ni borra tablas."""
    aws.crear_tabla()

    cargar_barrios.main([str(MUESTRA)], entrada=cargar)

    assert set(aws.nombres_de_operaciones()) == {"describe_table", "batch_write_item"}


def test_ca_05_5_dos_cargas_dejan_la_tabla_igual(aws):
    """CA-05.5: cada barrio se escribe por su barrio_id; correr dos veces no duplica."""
    aws.crear_tabla()

    cargar_barrios.main([str(MUESTRA)], entrada=cargar)
    primera = barrios_por_id(aws.barrios())
    cargar_barrios.main([str(MUESTRA)], entrada=cargar)

    assert len(aws.barrios()) == 3
    assert barrios_por_id(aws.barrios()) == primera == ESPERADO_MUESTRA


def test_ca_05_7_region_fija_aunque_la_terminal_diga_otra(aws, monkeypatch):
    """CA-05.7: con otra región configurada en la terminal, el script escribe en us-east-1."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "sa-east-1")
    monkeypatch.setenv("AWS_REGION", "sa-east-1")
    aws.crear_tabla(region="us-east-1")
    aws.crear_tabla(region="sa-east-1")

    cargar_barrios.main([str(MUESTRA)], entrada=cargar)

    assert aws.regiones == ["us-east-1"]
    assert len(aws.barrios(region="us-east-1")) == 3
    assert aws.barrios(region="sa-east-1") == []


def test_ca_05_7_carga_en_la_tabla_de_la_opcion(aws):
    """CA-05.7: con --tabla, los barrios van a esa tabla y no a avisacorte-barrios."""
    aws.crear_tabla()
    aws.crear_tabla("avisacorte-barrios-prueba")

    cargar_barrios.main([str(MUESTRA), "--tabla", "avisacorte-barrios-prueba"], entrada=cargar)

    assert barrios_por_id(aws.barrios("avisacorte-barrios-prueba")) == ESPERADO_MUESTRA
    assert aws.barrios() == []


class DynamoFalso:
    """Cliente falso: moto nunca devuelve UnprocessedItems. `no_procesa[i]` dice cuántos barrios
    del final de la llamada i quedan sin escribir; después de la lista, se escriben todos."""

    def __init__(self, no_procesa):
        self.no_procesa = list(no_procesa)
        self.llamadas = []
        self.escritos = {}

    def describe_table(self, TableName):
        return {"Table": {"TableName": TableName, "TableStatus": "ACTIVE"}}

    def batch_write_item(self, RequestItems):
        ((tabla, pedidos),) = RequestItems.items()
        self.llamadas.append(len(pedidos))
        cuantos = self.no_procesa.pop(0) if self.no_procesa else 0
        hechos, pendientes = pedidos[: len(pedidos) - cuantos], pedidos[len(pedidos) - cuantos :]
        for pedido in hechos:
            item = pedido["PutRequest"]["Item"]
            self.escritos[item["barrio_id"]["S"]] = item
        return {"UnprocessedItems": {tabla: pendientes} if pendientes else {}}


@pytest.fixture
def esperas(monkeypatch):
    """Registra las esperas entre reintentos sin dormir."""
    registro = []
    monkeypatch.setattr(cargar_barrios.time, "sleep", registro.append)
    return registro


def test_ca_05_1_reintenta_los_no_procesados(esperas):
    """CA-05.1 (reglas): los UnprocessedItems se reintentan con espera creciente."""
    falso = DynamoFalso(no_procesa=[2, 1])
    barrios = catalogo.leer_barrios(MUESTRA)

    faltantes = cargar_barrios.escribir(falso, TABLA, barrios)

    assert faltantes == 0
    assert falso.llamadas == [3, 2, 1]
    assert set(falso.escritos) == set(ESPERADO_MUESTRA)
    assert esperas == [0.5, 1]


def test_ca_05_1_cinco_reintentos_como_maximo(esperas):
    """CA-05.1 (reglas): tras 5 reintentos de un lote, se detiene y devuelve cuántos faltaron,
    contando los lotes que no llegó a enviar."""
    falso = DynamoFalso(no_procesa=[0, 4, 4, 4, 4, 4, 4])
    barrios = catalogo.leer_barrios(CATALOGO_REAL)

    faltantes = cargar_barrios.escribir(falso, TABLA, barrios)

    # Primer lote completo; el segundo, 1 intento + 5 reintentos; los 12 lotes siguientes, no.
    assert falso.llamadas == [25, 25, 4, 4, 4, 4, 4]
    assert esperas == [0.5, 1, 2, 4, 8]
    assert faltantes == 342 - 25 - 21


def test_ca_05_1_faltantes_terminan_con_error(esperas, monkeypatch, capsys):
    """CA-05.1 (reglas): si quedan barrios sin escribir, el script termina con error, dice cuántos
    faltaron y no dice que cargó todo."""
    falso = DynamoFalso(no_procesa=[1] * 6)
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: falso)

    with pytest.raises(SystemExit, match="Faltaron 1 de 3 barrios") as salida:
        cargar_barrios.main([str(MUESTRA)], entrada=cargar)

    assert isinstance(salida.value.code, str)
    assert "otra vez" in salida.value.code
    assert "Cargados" not in capsys.readouterr().out
