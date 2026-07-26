import hashlib
import hmac
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Any
from urllib.parse import unquote

import psycopg
import uvicorn
from fastapi import Depends, FastAPI, Header, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import (
    APIKeyHeader,
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from .models import (
    HospitalCreate,
    HospitalPatch,
    ServiceApiKeyCreate,
    ServiceApiKeyCreated,
    ServiceApiKeySummary,
)
from .repository import (
    HospitalConflict,
    HospitalNotFound,
    HospitalRepository,
    ServiceApiKeyNotFound,
    StaleVersion,
    etag_for,
    parse_etag,
)


ADMIN_KEY_HEADER = APIKeyHeader(name="X-OHDB-Admin-Key", auto_error=False)
SERVICE_KEY_BEARER = HTTPBearer(
    auto_error=False,
    bearerFormat="OHDB service API key",
    scheme_name="ServiceApiKey",
    description=(
        "在管理页面生成的服务 API Key，使用 "
        "`Authorization: Bearer <API_KEY>` 发送。"
    ),
)


def hash_service_api_key(api_key: str, pepper: str) -> str:
    return hashlib.sha256(f"{pepper}:{api_key}".encode("utf-8")).hexdigest()


def generate_service_api_key(pepper: str) -> tuple[str, str, str]:
    api_key = "ohdb_sk_" + secrets.token_urlsafe(32)
    return api_key, api_key[:20], hash_service_api_key(api_key, pepper)


def problem(
    request: Request,
    *,
    status_code: int,
    code: str,
    title: str,
    detail: str,
    field_errors: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload: dict[str, Any] = {
        "type": f"urn:ohdb:problem:{code}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": request.url.path,
        "code": code,
        "requestId": request.state.request_id,
    }
    if field_errors:
        payload["fieldErrors"] = field_errors
    return JSONResponse(
        status_code=status_code,
        content=payload,
        media_type="application/problem+json",
        headers=headers,
    )


def create_app(
    *,
    database_url: str | None = None,
    admin_api_key: str | None = None,
    api_key_pepper: str | None = None,
) -> FastAPI:
    configured_database_url = database_url or os.getenv("OHDB_DATABASE_URL")
    configured_admin_key = admin_api_key or os.getenv("OHDB_ADMIN_API_KEY")
    configured_api_key_pepper = api_key_pepper or os.getenv(
        "OHDB_API_KEY_PEPPER"
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not configured_database_url:
            raise RuntimeError("OHDB_DATABASE_URL is required")
        if not configured_admin_key:
            raise RuntimeError("OHDB_ADMIN_API_KEY is required")
        if not configured_api_key_pepper:
            raise RuntimeError("OHDB_API_KEY_PEPPER is required")
        app.state.repository = HospitalRepository(configured_database_url)
        yield

    app = FastAPI(
        title="OHDB Hospital Directory API",
        version="0.3.0",
        description=(
            "Authenticated hospital query APIs and administrator maintenance "
            "APIs."
        ),
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = request.headers.get(
            "X-Request-ID", str(uuid.uuid4())
        )
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(part) for part in error["loc"]),
                "code": error["type"],
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        return problem(
            request,
            status_code=422,
            code="validation_failed",
            title="Request validation failed",
            detail="One or more request values are invalid.",
            field_errors=errors,
        )

    @app.exception_handler(psycopg.errors.UniqueViolation)
    async def unique_violation_handler(
        request: Request, _: psycopg.errors.UniqueViolation
    ) -> JSONResponse:
        return problem(
            request,
            status_code=409,
            code="hospital_conflict",
            title="Hospital conflict",
            detail="A hospital with the same unique identifier already exists.",
        )

    def repository(request: Request) -> HospitalRepository:
        return request.app.state.repository

    def authenticate(
        request: Request, key: Annotated[str | None, Depends(ADMIN_KEY_HEADER)]
    ) -> str:
        if not key:
            raise _HttpProblem(
                401, "admin_key_required", "Authentication required", "Admin API key is required."
            )
        if not configured_admin_key or not hmac.compare_digest(
            key, configured_admin_key
        ):
            raise _HttpProblem(
                401, "admin_key_invalid", "Authentication failed", "Admin API key is invalid."
            )
        return "api-key-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]

    def authenticate_service(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(SERVICE_KEY_BEARER),
        ],
        repo: Annotated[HospitalRepository, Depends(repository)],
    ) -> dict[str, Any]:
        if credentials is None:
            raise _HttpProblem(
                401,
                "service_key_required",
                "Authentication required",
                "A service API key is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not configured_api_key_pepper:
            raise _HttpProblem(
                503,
                "service_key_unavailable",
                "Authentication unavailable",
                "Service API key authentication is not configured.",
            )
        key = repo.authenticate_service_api_key(
            hash_service_api_key(
                credentials.credentials, configured_api_key_pepper
            ),
            required_scope="hospitals:read",
        )
        if key is None:
            raise _HttpProblem(
                401,
                "service_key_invalid",
                "Authentication failed",
                "The service API key is invalid, expired, or revoked.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return key

    @app.exception_handler(_HttpProblem)
    async def http_problem_handler(
        request: Request, exc: _HttpProblem
    ) -> JSONResponse:
        return problem(
            request,
            status_code=exc.status_code,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            headers=exc.headers,
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(
        "/v1/admin/api-keys",
        response_model=list[ServiceApiKeySummary],
    )
    def list_service_api_keys(
        _: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
    ) -> list[dict[str, Any]]:
        return repo.list_service_api_keys()

    @app.post(
        "/v1/admin/api-keys",
        status_code=status.HTTP_201_CREATED,
        response_model=ServiceApiKeyCreated,
    )
    def create_service_api_key(
        payload: ServiceApiKeyCreate,
        actor_id: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
    ) -> dict[str, Any]:
        if not payload.name.strip():
            raise _HttpProblem(
                422,
                "validation_failed",
                "Request validation failed",
                "API key name cannot be blank.",
            )
        expires_at = payload.expiresAt
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at and expires_at <= datetime.now(timezone.utc):
            raise _HttpProblem(
                422,
                "validation_failed",
                "Request validation failed",
                "API key expiration must be in the future.",
            )
        if not configured_api_key_pepper:
            raise _HttpProblem(
                503,
                "service_key_unavailable",
                "API key generation unavailable",
                "Service API key generation is not configured.",
            )
        api_key, key_prefix, key_hash = generate_service_api_key(
            configured_api_key_pepper
        )
        summary = repo.create_service_api_key(
            name=payload.name,
            key_prefix=key_prefix,
            key_hash=key_hash,
            scopes=["hospitals:read"],
            expires_at=expires_at,
            created_by=actor_id,
        )
        return {"key": summary, "apiKey": api_key}

    @app.delete(
        "/v1/admin/api-keys/{key_id}",
        status_code=status.HTTP_204_NO_CONTENT,
    )
    def revoke_service_api_key(
        key_id: str,
        actor_id: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
    ) -> Response:
        try:
            uuid.UUID(key_id)
            repo.revoke_service_api_key(key_id, revoked_by=actor_id)
        except (ServiceApiKeyNotFound, ValueError) as exc:
            raise _HttpProblem(
                404,
                "service_key_not_found",
                "API key not found",
                "The service API key does not exist.",
            ) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/v1/hospitals")
    def list_public_hospitals(
        response: Response,
        _: Annotated[dict[str, Any], Depends(authenticate_service)],
        repo: Annotated[HospitalRepository, Depends(repository)],
        query: Annotated[str | None, Query(alias="q", min_length=1)] = None,
        province_code: Annotated[
            str | None, Query(alias="provinceCode")
        ] = None,
        city_code: Annotated[str | None, Query(alias="cityCode")] = None,
        district_code: Annotated[
            str | None, Query(alias="districtCode")
        ] = None,
        grade: str | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> dict[str, Any]:
        response.headers["OHDB-Data-Version"] = "development-beijing-sample"
        response.headers["OHDB-Schema-Version"] = "0.1.0"
        try:
            page = repo.list_hospitals(
                query=query,
                province_code=province_code,
                city_code=city_code,
                district_code=district_code,
                grade=grade,
                registration_number=None,
                include_deleted=False,
                cursor=cursor,
                limit=limit,
            )
        except ValueError as exc:
            raise _HttpProblem(
                400, "invalid_cursor", "Invalid cursor", str(exc)
            ) from exc
        return {
            "items": [item["hospital"] for item in page["items"]],
            "page": page["page"],
        }

    @app.get("/v1/hospitals/{hospital_id}")
    def get_public_hospital(
        hospital_id: str,
        response: Response,
        _: Annotated[dict[str, Any], Depends(authenticate_service)],
        repo: Annotated[HospitalRepository, Depends(repository)],
    ) -> dict[str, Any]:
        try:
            item = repo.get_hospital(hospital_id, include_deleted=False)
        except (HospitalNotFound, ValueError) as exc:
            raise _HttpProblem(
                404, "hospital_not_found", "Hospital not found", "The hospital does not exist."
            ) from exc
        response.headers["OHDB-Data-Version"] = "development-beijing-sample"
        response.headers["OHDB-Schema-Version"] = "0.1.0"
        return item["hospital"]

    @app.get("/v1/admin/hospitals")
    def list_admin_hospitals(
        request: Request,
        _: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
        query: Annotated[str | None, Query(alias="q", min_length=1)] = None,
        province_code: Annotated[
            str | None, Query(alias="provinceCode")
        ] = None,
        city_code: Annotated[str | None, Query(alias="cityCode")] = None,
        district_code: Annotated[
            str | None, Query(alias="districtCode")
        ] = None,
        grade: str | None = None,
        registration_number: Annotated[
            str | None, Query(alias="registrationNumber")
        ] = None,
        include_deleted: Annotated[
            bool, Query(alias="includeDeleted")
        ] = False,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> dict[str, Any]:
        try:
            return repo.list_hospitals(
                query=query,
                province_code=province_code,
                city_code=city_code,
                district_code=district_code,
                grade=grade,
                registration_number=registration_number,
                include_deleted=include_deleted,
                cursor=cursor,
                limit=limit,
            )
        except ValueError as exc:
            raise _HttpProblem(
                400, "invalid_cursor", "Invalid cursor", str(exc)
            ) from exc

    @app.get("/v1/admin/hospitals/{hospital_id}")
    def get_admin_hospital(
        hospital_id: str,
        response: Response,
        _: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
    ) -> dict[str, Any]:
        try:
            item = repo.get_hospital(hospital_id, include_deleted=True)
        except (HospitalNotFound, ValueError) as exc:
            raise _HttpProblem(
                404, "hospital_not_found", "Hospital not found", "The hospital does not exist."
            ) from exc
        response.headers["ETag"] = etag_for(
            hospital_id, item["recordVersion"]
        )
        return item

    @app.post(
        "/v1/admin/hospitals",
        status_code=status.HTTP_201_CREATED,
    )
    def create_hospital(
        request: Request,
        response: Response,
        payload: HospitalCreate,
        actor_id: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
        idempotency_key: Annotated[
            str, Header(alias="Idempotency-Key", min_length=8, max_length=200)
        ],
        change_reason: Annotated[
            str, Header(alias="X-Change-Reason", min_length=3, max_length=500)
        ],
    ) -> dict[str, Any]:
        try:
            item = repo.create_hospital(
                payload,
                actor_id=actor_id,
                change_reason=unquote(change_reason),
                idempotency_key=idempotency_key,
                request_id=request.state.request_id,
            )
        except HospitalConflict as exc:
            raise _HttpProblem(
                409, "hospital_conflict", "Hospital conflict", str(exc)
            ) from exc
        hospital_id = item["hospital"]["id"]
        response.headers["Location"] = f"/v1/admin/hospitals/{hospital_id}"
        response.headers["ETag"] = etag_for(
            hospital_id, item["recordVersion"]
        )
        return item

    @app.patch("/v1/admin/hospitals/{hospital_id}")
    def update_hospital(
        hospital_id: str,
        request: Request,
        response: Response,
        payload: HospitalPatch,
        actor_id: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
        if_match: Annotated[str, Header(alias="If-Match")],
        change_reason: Annotated[
            str, Header(alias="X-Change-Reason", min_length=3, max_length=500)
        ],
    ) -> dict[str, Any]:
        try:
            expected_version = parse_etag(if_match, hospital_id)
            item = repo.update_hospital(
                hospital_id,
                payload,
                expected_version=expected_version,
                actor_id=actor_id,
                change_reason=unquote(change_reason),
                request_id=request.state.request_id,
            )
        except ValueError as exc:
            raise _HttpProblem(
                400, "invalid_if_match", "Invalid If-Match", str(exc)
            ) from exc
        except HospitalNotFound as exc:
            raise _HttpProblem(
                404, "hospital_not_found", "Hospital not found", "The hospital does not exist."
            ) from exc
        except StaleVersion as exc:
            raise _HttpProblem(
                412,
                "record_version_stale",
                "Hospital has changed",
                "Reload the hospital and retry the update.",
            ) from exc
        except HospitalConflict as exc:
            raise _HttpProblem(
                409, "hospital_conflict", "Hospital conflict", str(exc)
            ) from exc
        response.headers["ETag"] = etag_for(
            hospital_id, item["recordVersion"]
        )
        return item

    @app.delete(
        "/v1/admin/hospitals/{hospital_id}",
        status_code=status.HTTP_204_NO_CONTENT,
    )
    def delete_hospital(
        hospital_id: str,
        request: Request,
        actor_id: Annotated[str, Depends(authenticate)],
        repo: Annotated[HospitalRepository, Depends(repository)],
        if_match: Annotated[str, Header(alias="If-Match")],
        change_reason: Annotated[
            str, Header(alias="X-Change-Reason", min_length=3, max_length=500)
        ],
    ) -> Response:
        try:
            expected_version = parse_etag(if_match, hospital_id)
            repo.delete_hospital(
                hospital_id,
                expected_version=expected_version,
                actor_id=actor_id,
                change_reason=unquote(change_reason),
                request_id=request.state.request_id,
            )
        except ValueError as exc:
            raise _HttpProblem(
                400, "invalid_if_match", "Invalid If-Match", str(exc)
            ) from exc
        except HospitalNotFound as exc:
            raise _HttpProblem(
                404, "hospital_not_found", "Hospital not found", "The hospital does not exist."
            ) from exc
        except StaleVersion as exc:
            raise _HttpProblem(
                412,
                "record_version_stale",
                "Hospital has changed",
                "Reload the hospital and retry the deletion.",
            ) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app


class _HttpProblem(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        title: str,
        detail: str,
        *,
        headers: dict[str, str] | None = None,
    ):
        self.status_code = status_code
        self.code = code
        self.title = title
        self.detail = detail
        self.headers = headers


app = create_app()


def run() -> None:
    uvicorn.run(
        "ohdb_hospital_directory.api.main:app",
        host=os.getenv("OHDB_API_HOST", "127.0.0.1"),
        port=int(os.getenv("OHDB_API_PORT", "8000")),
        reload=os.getenv("OHDB_API_RELOAD", "").lower() in {"1", "true", "yes"},
    )


if __name__ == "__main__":
    run()
