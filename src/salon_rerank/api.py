from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, JsonValue

from .bench_borrow import service as bench_borrow
from .comparison import compare
from .documents import DocumentError, read_scenario
from .receipt import verify
from .workflow import STAGES, WorkflowError, probe, run

app = FastAPI(title="发型师培训排班重排", version="1.0.0")


class Amendment(BaseModel):
    original: dict[str, JsonValue]
    amendment: dict[str, JsonValue]


@app.exception_handler(WorkflowError)
async def report_error(_, error):
    return JSONResponse(
        status_code=404 if error.code == "UNKNOWN_STAGE" else 422,
        content={"detail": error.payload},
    )


@app.exception_handler(bench_borrow.StageInputError)
async def report_bench_borrow_error(_, error):
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "STAGE_INPUT_REJECTED",
                "stage": error.stage,
                "fields": error.fields,
            }
        },
    )


@app.get("/healthz")
def health():
    return {"status": "ready", "version": app.version}


@app.get("/api/scenarios/{name}")
def scenario(name: Literal["regular", "exception"]):
    return {"case": name, "values": read_scenario(name)}


@app.exception_handler(DocumentError)
async def unavailable_sample(_, error):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.get("/api/demo/{name}")
def demo(name: Literal["regular", "exception"]):
    return run(read_scenario(name), summary=True)


app.post("/api/run")(run)


@app.post("/api/compare")
def compare_documents(document: Amendment):
    return compare(document.original, document.amendment)


@app.post("/api/verify")
def check_receipt(document: dict[str, dict[str, JsonValue]]):
    try:
        return verify(document.get("receipt", {}), document.get("source"))
    except (KeyError, ValueError, TypeError) as error:
        raise HTTPException(422, "决策单格式错误") from error


def read_stage(name):
    def inspect(document: dict[str, dict[str, JsonValue] | None]):
        return probe(name, document.get("values"))

    return inspect


for stage, service in STAGES.items():
    app.add_api_route(
        f"/api/{stage}/schema", service.schema, methods=["GET"], tags=[stage]
    )
    app.add_api_route(
        f"/api/{stage}/inspect", read_stage(stage), methods=["POST"], tags=[stage]
    )


app.add_api_route(
    "/api/bench_borrow/schema",
    bench_borrow.schema,
    methods=["GET"],
    tags=["bench_borrow"],
)


@app.post("/api/bench_borrow/inspect", tags=["bench_borrow"])
def inspect_bench_borrow(document: dict[str, dict[str, JsonValue] | None]):
    return bench_borrow.inspect(document.get("values"))


@app.post("/api/bench-borrow", tags=["bench_borrow"])
def issue_bench_borrow(document: dict[str, JsonValue]):
    return bench_borrow.execute(document)
