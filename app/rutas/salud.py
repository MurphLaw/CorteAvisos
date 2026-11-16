from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Para el ALB: no depende de DynamoDB, SQS ni ningún servicio externo."""
    return {"estado": "ok"}
