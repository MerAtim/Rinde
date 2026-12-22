"""Raíz de composición: arma la aplicación y conecta cada puerto con su adaptador."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import timedelta
from importlib.metadata import version

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from rinde.accounts.api.errors import accounts_error_handler
from rinde.accounts.api.router import router as accounts_router
from rinde.accounts.application.unit import AccountsUnitFactory
from rinde.accounts.application.use_cases import AccountsDependencies, GetAccount
from rinde.accounts.domain.errors import AccountError
from rinde.accounts.infrastructure.factory import (
    SqlAlchemyAccountsUnitFactory,
    SqlAlchemyTransaction,
)
from rinde.accounts.infrastructure.repositories import SqlAlchemyAccountRepository
from rinde.alerts.api.router import router as alerts_router
from rinde.alerts.application.unit import AlertsGateways, AlertsUnitFactory
from rinde.alerts.infrastructure.factory import SqlAlchemyAlertsUnitFactory
from rinde.alerts.infrastructure.gateways import BudgetsMonthReader
from rinde.alerts.infrastructure.gateways import (
    TransactionsCategoryReader as AlertsCategoryReader,
)
from rinde.alerts.infrastructure.subscriptions import EvaluateOnExpense
from rinde.auth.api.cookies import SessionCookie
from rinde.auth.api.errors import auth_error_handler
from rinde.auth.api.identity import identify_user
from rinde.auth.api.router import router as auth_router
from rinde.auth.application.dependencies import AuthServices
from rinde.auth.application.ports import SecretCipher
from rinde.auth.application.unit import AuthUnitFactory
from rinde.auth.domain.errors import AuthError
from rinde.auth.infrastructure.argon2_hasher import Argon2PasswordHasher
from rinde.auth.infrastructure.factory import SqlAlchemyAuthUnitFactory
from rinde.auth.infrastructure.pwned_passwords import PwnedPasswordsChecker
from rinde.auth.infrastructure.secret_cipher import AesGcmSecretCipher, UnavailableSecretCipher
from rinde.auth.infrastructure.security_log import LoggingSecurityLog
from rinde.auth.infrastructure.system import SecureRandomSecrets
from rinde.budgets.api.errors import budgets_error_handler
from rinde.budgets.api.router import router as budgets_router
from rinde.budgets.application.unit import BudgetsGateways, BudgetsUnitFactory
from rinde.budgets.domain.errors import BudgetError
from rinde.budgets.infrastructure.factory import SqlAlchemyBudgetsUnitFactory
from rinde.budgets.infrastructure.gateways import (
    PreferencesRateTypeReader,
    TransactionsCategoryReader,
    TransactionsSpendingReader,
)
from rinde.budgets.infrastructure.gateways import (
    RatesConverterFactory as BudgetsConverterFactory,
)
from rinde.config import Settings, get_settings
from rinde.dashboard.api.router import router as dashboard_router
from rinde.dashboard.application.ports import Clock
from rinde.dashboard.application.use_cases import DashboardDependencies, GetDashboard
from rinde.dashboard.infrastructure.gateways import (
    InflationPriceIndexReader,
    PreferencesReferenceReader,
    RatesConverterFactory,
    TransactionsLedgerReader,
)
from rinde.demo.application.seed import SeedDemo
from rinde.demo.infrastructure.writer import ModulesDemoWriter
from rinde.health.api.router import router as health_router
from rinde.health.application.check_readiness import CheckReadiness, DatabaseProbe
from rinde.health.infrastructure.database_probe import SqlAlchemyDatabaseProbe
from rinde.imports.api.errors import imports_error_handler
from rinde.imports.api.router import router as imports_router
from rinde.imports.application.unit import ImportsGateways, ImportsUnitFactory
from rinde.imports.domain.errors import StatementImportError
from rinde.imports.domain.statement import MAX_BYTES as MAX_IMPORT_BYTES
from rinde.imports.infrastructure.factory import SqlAlchemyImportsUnitFactory
from rinde.imports.infrastructure.gateways import (
    TransactionsAccountInspector,
    TransactionsRegistrar,
)
from rinde.imports.infrastructure.gateways import (
    TransactionsCategoryReader as ImportsCategoryReader,
)
from rinde.imports.infrastructure.sandbox import SandboxedPdfText
from rinde.inflation.application.unit import InflationUnitFactory
from rinde.inflation.infrastructure.factory import (
    SqlAlchemyInflationUnitFactory,
    build_cpi_provider,
)
from rinde.preferences.api.errors import preferences_error_handler
from rinde.preferences.api.router import router as preferences_router
from rinde.preferences.application.unit import PreferencesUnitFactory
from rinde.preferences.domain.errors import PreferencesError
from rinde.preferences.infrastructure.factory import SqlAlchemyPreferencesUnitFactory
from rinde.privacy.api.router import router as privacy_router
from rinde.privacy.application.use_cases import ExportPersonalData, PrivacyDependencies
from rinde.privacy.infrastructure import gateways as privacy
from rinde.rates.api.errors import rates_error_handler
from rinde.rates.api.router import router as rates_router
from rinde.rates.application.unit import RatesUnitFactory
from rinde.rates.domain.errors import RateError
from rinde.rates.infrastructure.factory import (
    SourceUrls,
    SqlAlchemyRatesUnitFactory,
    build_history_provider,
    build_rate_provider,
)
from rinde.shared.api.body_limit import BodySizeLimitMiddleware
from rinde.shared.api.csrf import CsrfRejectedError, csrf_error_handler
from rinde.shared.api.errors import domain_error_handler
from rinde.shared.api.origin import OriginSecretMiddleware
from rinde.shared.domain.errors import DomainError
from rinde.shared.infrastructure.clock import SystemClock
from rinde.shared.infrastructure.events import InProcessEventBus
from rinde.shared.infrastructure.security_log import configure_security_log
from rinde.shared.infrastructure.telemetry import Tracing, otlp_tracing
from rinde.transactions.api.errors import transactions_error_handler
from rinde.transactions.api.installments import router as installments_router
from rinde.transactions.api.recurring import router as recurring_router
from rinde.transactions.api.router import router as transactions_router
from rinde.transactions.application.events import ExpenseRecorded
from rinde.transactions.application.unit import TransactionsUnitFactory
from rinde.transactions.domain.errors import CategoryError, TransactionError, TransferError
from rinde.transactions.infrastructure.accounts_gateway import AccountsApplicationGateway
from rinde.transactions.infrastructure.factory import SqlAlchemyTransactionsUnitFactory

API_PREFIX = "/api"
# El prefijo __Host- obliga a Secure, Path=/ y sin Domain: la cookie no se comparte con nadie.
SECURE_COOKIE_NAME = "__Host-rinde_session"
PLAIN_COOKIE_NAME = "rinde_session"
SECONDS_PER_DAY = 24 * 60 * 60
# El cuerpo más grande que se acepta: un archivo de importación y lo que lo
# envuelve en el formulario. Los demás pedidos son JSON de pocos kilobytes.
MAX_BODY_BYTES = MAX_IMPORT_BYTES + 64 * 1024


# Un parámetro por módulo con infraestructura reemplazable: la cantidad crece con
# los módulos, no con la complejidad de la función. Todos son opcionales y por nombre.
# Lo mismo con las sentencias: es la raíz de composición, y arma cada módulo en
# una línea recta, sin ramas que la complejidad cuente.
def create_app(  # noqa: PLR0913, PLR0915
    settings: Settings | None = None,
    *,
    database_probe: DatabaseProbe | None = None,
    auth_factory: AuthUnitFactory | None = None,
    accounts_factory: AccountsUnitFactory | None = None,
    transactions_factory: TransactionsUnitFactory | None = None,
    rates_factory: RatesUnitFactory | None = None,
    preferences_factory: PreferencesUnitFactory | None = None,
    budgets_factory: BudgetsUnitFactory | None = None,
    alerts_factory: AlertsUnitFactory | None = None,
    imports_factory: ImportsUnitFactory | None = None,
    inflation_factory: InflationUnitFactory | None = None,
    dashboard_clock: Clock | None = None,
    event_bus: InProcessEventBus | None = None,
    tracing: Tracing | None = None,
) -> FastAPI:
    """Crea la aplicación.

    Los parámetros opcionales permiten reemplazar la infraestructura en los tests.
    """
    config = settings or get_settings()
    configure_security_log()
    # Trazas solo si hay destino configurado (ADR-0042); los tests pasan uno en memoria.
    if tracing is None and config.otlp_endpoint is not None:
        tracing = otlp_tracing(
            config.otlp_endpoint, version=config.version, environment=config.environment
        )
    engine: AsyncEngine | None = None
    http_client: httpx.AsyncClient | None = None

    def shared_http_client() -> httpx.AsyncClient:
        nonlocal http_client
        if http_client is None:
            http_client = httpx.AsyncClient(headers={"User-Agent": f"rinde-api/{version('rinde')}"})
            if tracing is not None:
                tracing.instrument_client(http_client)
        return http_client

    def shared_engine() -> AsyncEngine:
        nonlocal engine
        if engine is None:
            engine = create_async_engine(config.database_url.get_secret_value(), pool_pre_ping=True)
            if tracing is not None:
                tracing.instrument_engine(engine)
        return engine

    # Uno por aplicación: los módulos publican en él y acá se suscriben los
    # interesados (ADR-0022). Los tests pasan el mismo a sus fábricas en memoria.
    events = event_bus or InProcessEventBus()

    if database_probe is None:
        database_probe = SqlAlchemyDatabaseProbe(shared_engine())
    accounts_factory = accounts_factory or SqlAlchemyAccountsUnitFactory(
        async_sessionmaker(shared_engine(), expire_on_commit=False), SystemClock()
    )

    transactions_factory = transactions_factory or _sql_transactions(
        async_sessionmaker(shared_engine(), expire_on_commit=False), events
    )

    rates_factory = rates_factory or _sql_rates(
        async_sessionmaker(shared_engine(), expire_on_commit=False), shared_http_client(), config
    )

    preferences_factory = preferences_factory or SqlAlchemyPreferencesUnitFactory(
        async_sessionmaker(shared_engine(), expire_on_commit=False), SystemClock()
    )

    inflation_factory = inflation_factory or _sql_inflation(
        async_sessionmaker(shared_engine(), expire_on_commit=False), shared_http_client(), config
    )

    # El dashboard no tiene infraestructura propia: lee a los otros módulos por
    # su capa de aplicación, con las mismas fábricas que usan sus endpoints.
    dashboard = GetDashboard(
        DashboardDependencies(
            ledger=TransactionsLedgerReader(transactions_factory),
            references=PreferencesReferenceReader(preferences_factory),
            converters=RatesConverterFactory(rates_factory),
            prices=InflationPriceIndexReader(inflation_factory),
            clock=dashboard_clock or SystemClock(),
        )
    )

    budgets_factory = budgets_factory or _sql_budgets(
        async_sessionmaker(shared_engine(), expire_on_commit=False),
        transactions_factory,
        preferences_factory,
        rates_factory,
    )
    alerts_factory = alerts_factory or _sql_alerts(
        async_sessionmaker(shared_engine(), expire_on_commit=False),
        budgets_factory,
        transactions_factory,
    )
    imports_factory = imports_factory or _sql_imports(
        async_sessionmaker(shared_engine(), expire_on_commit=False), transactions_factory
    )
    # Un gasto evalúa las alertas de su dueño, después de confirmarse (ADR-0022).
    events.subscribe(ExpenseRecorded, EvaluateOnExpense(alerts_factory))

    # Auth va al final: la demo se siembra por los casos de uso de los otros
    # módulos, con las mismas fábricas que usan sus endpoints (ADR-0028).
    if auth_factory is None:
        auth_factory = SqlAlchemyAuthUnitFactory(
            async_sessionmaker(shared_engine(), expire_on_commit=False),
            AuthServices(
                hasher=Argon2PasswordHasher(),
                breaches=PwnedPasswordsChecker(
                    shared_http_client(), base_url=config.pwned_passwords_url
                ),
                clock=SystemClock(),
                secrets=SecureRandomSecrets(),
                session_ttl=timedelta(days=config.session_ttl_days),
                demo_seeder=SeedDemo(
                    ModulesDemoWriter(accounts_factory, transactions_factory, budgets_factory),
                    SystemClock(),
                ),
                security_log=LoggingSecurityLog(),
                cipher=_secret_cipher(config),
            ),
        )

    privacy_export = _privacy_export(
        auth=auth_factory,
        preferences=preferences_factory,
        accounts=accounts_factory,
        transactions=transactions_factory,
        budgets=budgets_factory,
        alerts=alerts_factory,
        imports=imports_factory,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # El cierre corre aunque la aplicación se detenga por un error, y cada
        # paso corre aunque falle el anterior. Se registran al revés del orden
        # en que se cierran: el cliente HTTP, la base y por último las trazas.
        async with AsyncExitStack() as cleanup:
            if tracing is not None:
                cleanup.callback(tracing.shutdown)
            if engine is not None:
                cleanup.push_async_callback(engine.dispose)
            if http_client is not None:
                cleanup.push_async_callback(http_client.aclose)
            yield

    # En producción no se publica la documentación interactiva: menos superficie de ataque.
    docs_enabled = not config.is_production
    app = FastAPI(
        title="Rinde API",
        version=version("rinde"),
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs_enabled else None,
        docs_url=f"{API_PREFIX}/docs" if docs_enabled else None,
        redoc_url=None,
    )
    app.state.version = config.version
    app.state.check_readiness = CheckReadiness(database_probe)
    app.state.auth_factory = auth_factory
    app.state.identify = identify_user
    app.state.accounts_factory = accounts_factory
    app.state.transactions_factory = transactions_factory
    app.state.rates_factory = rates_factory
    app.state.preferences_factory = preferences_factory
    app.state.dashboard = dashboard
    app.state.budgets_factory = budgets_factory
    app.state.alerts_factory = alerts_factory
    app.state.imports_factory = imports_factory
    app.state.privacy_export = privacy_export
    _add_middlewares(app, config)
    app.state.session_cookie = SessionCookie(
        name=SECURE_COOKIE_NAME if config.session_cookie_secure else PLAIN_COOKIE_NAME,
        secure=config.session_cookie_secure,
        max_age_seconds=config.session_ttl_days * SECONDS_PER_DAY,
    )
    _register_modules(app)
    if tracing is not None:
        tracing.instrument_app(app)
    return app


def _add_middlewares(app: FastAPI, config: Settings) -> None:
    """El último que se agrega es el primero que corre.

    Primero se mira el origen (ADR-0032), y después el tamaño del cuerpo: un
    pedido que no viene del Worker no llega ni a leerse. La configuración ya
    exige el secreto en producción; esto es la segunda barrera, por si alguien
    la arma sin validarla.
    """
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_BODY_BYTES)
    if config.origin_secrets:
        app.add_middleware(OriginSecretMiddleware, secrets=config.origin_secrets)
    elif config.is_production:
        msg = "En producción hace falta RINDE_ORIGIN_SECRET (ADR-0032)"
        raise RuntimeError(msg)


def _secret_cipher(config: Settings) -> SecretCipher:
    """Sin clave, solo fuera de producción: la verificación en dos pasos falla cerrado."""
    key = config.two_factor_key_bytes
    return AesGcmSecretCipher(key) if key is not None else UnavailableSecretCipher()


def _sql_rates(
    sessionmaker: async_sessionmaker[AsyncSession], client: httpx.AsyncClient, config: Settings
) -> RatesUnitFactory:
    clock = SystemClock()
    urls = SourceUrls(
        dolarapi=config.dolarapi_url,
        argentinadatos=config.argentinadatos_url,
        criptoya=config.criptoya_url,
        kraken=config.kraken_url,
        bitstamp=config.bitstamp_url,
    )
    return SqlAlchemyRatesUnitFactory(
        sessionmaker,
        build_rate_provider(client, clock, urls),
        build_history_provider(client, clock, urls),
        clock,
    )


def _sql_inflation(
    sessionmaker: async_sessionmaker[AsyncSession], client: httpx.AsyncClient, config: Settings
) -> InflationUnitFactory:
    clock = SystemClock()
    return SqlAlchemyInflationUnitFactory(
        sessionmaker, build_cpi_provider(client, clock, base_url=config.datos_gob_ar_url), clock
    )


def _sql_transactions(
    sessionmaker: async_sessionmaker[AsyncSession], events: InProcessEventBus
) -> TransactionsUnitFactory:
    clock = SystemClock()

    def account_gateway(session: AsyncSession) -> AccountsApplicationGateway:
        """Movimientos ve las cuentas por el caso de uso de cuentas, en la misma sesión."""
        return AccountsApplicationGateway(
            GetAccount(
                AccountsDependencies(
                    accounts=SqlAlchemyAccountRepository(session),
                    transaction=SqlAlchemyTransaction(session),
                    clock=clock,
                )
            )
        )

    return SqlAlchemyTransactionsUnitFactory(sessionmaker, clock, account_gateway, events)


def _sql_budgets(
    sessionmaker: async_sessionmaker[AsyncSession],
    transactions: TransactionsUnitFactory,
    preferences: PreferencesUnitFactory,
    rates: RatesUnitFactory,
) -> BudgetsUnitFactory:
    """Presupuestos lee a los otros módulos por su capa de aplicación, con las mismas
    fábricas que usan sus endpoints, como el dashboard.
    """
    return SqlAlchemyBudgetsUnitFactory(
        sessionmaker,
        BudgetsGateways(
            categories=TransactionsCategoryReader(transactions),
            spending=TransactionsSpendingReader(transactions),
            rate_types=PreferencesRateTypeReader(preferences),
            converters=BudgetsConverterFactory(rates),
        ),
        SystemClock(),
    )


def _sql_alerts(
    sessionmaker: async_sessionmaker[AsyncSession],
    budgets: BudgetsUnitFactory,
    transactions: TransactionsUnitFactory,
) -> AlertsUnitFactory:
    return SqlAlchemyAlertsUnitFactory(
        sessionmaker,
        AlertsGateways(
            budgets=BudgetsMonthReader(budgets),
            categories=AlertsCategoryReader(transactions),
        ),
        SystemClock(),
    )


def _sql_imports(
    sessionmaker: async_sessionmaker[AsyncSession], transactions: TransactionsUnitFactory
) -> ImportsUnitFactory:
    """Importación escribe en movimientos por su capa de aplicación (ADR-0023)."""
    return SqlAlchemyImportsUnitFactory(
        sessionmaker,
        ImportsGateways(
            accounts=TransactionsAccountInspector(transactions),
            registrar=TransactionsRegistrar(transactions),
            categories=ImportsCategoryReader(transactions),
            pdf=SandboxedPdfText(),
        ),
        SystemClock(),
    )


def _privacy_export(  # noqa: PLR0913  (una fábrica por módulo que se exporta)
    *,
    auth: AuthUnitFactory,
    preferences: PreferencesUnitFactory,
    accounts: AccountsUnitFactory,
    transactions: TransactionsUnitFactory,
    budgets: BudgetsUnitFactory,
    alerts: AlertsUnitFactory,
    imports: ImportsUnitFactory,
) -> ExportPersonalData:
    """Como el dashboard: la exportación lee a cada módulo por su capa de
    aplicación, con las mismas fábricas que usan sus endpoints (ADR-0034).
    """
    return ExportPersonalData(
        PrivacyDependencies(
            profile=privacy.AuthProfileReader(auth),
            preferences=privacy.ModulePreferencesReader(preferences),
            accounts=privacy.ModuleAccountsReader(accounts),
            ledger=privacy.TransactionsLedgerReader(transactions),
            budgets=privacy.ModuleBudgetsReader(budgets),
            alerts=privacy.ModuleAlertsReader(alerts),
            imports=privacy.ModuleImportsReader(imports),
            clock=SystemClock(),
        )
    )


def _register_modules(app: FastAPI) -> None:
    """Los manejadores de errores y los routers de cada módulo."""
    # Del más general al más específico: Starlette elige el manejador más cercano
    # en la jerarquía del error, así cada módulo sigue traduciendo los suyos.
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(CsrfRejectedError, csrf_error_handler)
    app.add_exception_handler(AuthError, auth_error_handler)
    app.add_exception_handler(AccountError, accounts_error_handler)
    app.add_exception_handler(TransactionError, transactions_error_handler)
    app.add_exception_handler(CategoryError, transactions_error_handler)
    app.add_exception_handler(TransferError, transactions_error_handler)
    app.add_exception_handler(RateError, rates_error_handler)
    app.add_exception_handler(PreferencesError, preferences_error_handler)
    app.add_exception_handler(BudgetError, budgets_error_handler)
    app.add_exception_handler(StatementImportError, imports_error_handler)
    for router in (
        health_router,
        auth_router,
        accounts_router,
        transactions_router,
        installments_router,
        recurring_router,
        rates_router,
        preferences_router,
        dashboard_router,
        budgets_router,
        alerts_router,
        imports_router,
        privacy_router,
    ):
        app.include_router(router, prefix=API_PREFIX)
