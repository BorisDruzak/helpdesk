"""Helpdesk ticket/process facade with Endpoint-owned device operations."""

import sys
from aiohttp import web
from loguru import logger
from pathlib import Path

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

from tech.log_buffer import capture_loguru_message

# Import configuration and core modules
from config import (
    SERVER_HOST,
    SERVER_PORT,
    SERVER_DATA_ROOT,
    UPLOAD_DIR,
    LOG_LEVEL,
    LOG_FORMAT,
    DATABASE_URL,
    ENABLE_DB_PERSISTENCE,
    ENDPOINT_DIAGNOSTIC_EXECUTION_MODE,
    ENDPOINT_OPERATION_RECONCILE_BATCH_SIZE,
    ENDPOINT_OPERATION_RECONCILE_INTERVAL_SECONDS,
    ENDPOINT_PORT_MODE,
    SERVER_PUBLIC_BASE_URL,
    WEB_SESSION_COOKIE_SECURE,
    is_strict_runtime_mode,
    validate_security_config,
)
# Этап 7.2: очистка истёкших артефактов
ARTIFACTS_CLEANUP_INTERVAL_SEC = 3600  # 1 час
from state_manager import StateManager
from app_keys import OBSERVER_REFRESH_RUNTIME_APP_KEY, STATE_APP_KEY, bind_app_value
from routes import setup_routes
from observability.sentry import configure_sentry
from observability.access_log import QuerySafeAccessLogger, safe_oidc_callback_errors

# Import database initialization
from app.db import get_session, init_db, shutdown_db
from app.db.engine import get_session_maker
from app.repos.operations_repo import OperationsRepo
from websocket.ui_publisher import UiPublisherImpl

# PR#7: Import operation watchdog
from app.services.operation_watchdog import get_watchdog

# Phase G2: Import asyncio and datetime for housekeeping
import asyncio
from datetime import datetime, timezone, timedelta


def _configure_utf8_stdio() -> None:
    """Force UTF-8 for console streams to avoid mojibake on Windows."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


async def housekeeping_cleanup_task(app: web.Application):
    """
    Phase G2: Периодический cleanup runtime cache.
    
    Выполняется каждые 10 минут:
    - Очищает неактивные сессии (last_activity_at > 30 мин)
    - Ограничивает размер ticket_seen_message_ids (max 10k IDs per ticket)
    """
    state: StateManager = app['state']
    logger.info("[HOUSEKEEPING] Cleanup task started")
    
    while True:
        try:
            await asyncio.sleep(600)  # Каждые 10 минут
            
            current_time = datetime.now(timezone.utc)
            
            # Cleanup inactive sessions (last_activity_at > 30 мин)
            inactive_threshold = current_time - timedelta(minutes=30)
            sessions_to_remove = []
            
            for ticket_id, session in state.sessions_by_ticket.items():
                # Проверяем last_activity_at
                if hasattr(session, 'last_activity_at') and session.last_activity_at:
                    # Если last_activity_at - строка, преобразуем в datetime
                    if isinstance(session.last_activity_at, str):
                        from dateutil import parser
                        last_activity = parser.isoparse(session.last_activity_at)
                    else:
                        last_activity = session.last_activity_at
                    
                    # Убедимся, что last_activity timezone-aware
                    if last_activity.tzinfo is None:
                        last_activity = last_activity.replace(tzinfo=timezone.utc)
                    
                    if last_activity < inactive_threshold:
                        sessions_to_remove.append(ticket_id)
            
            # Удаляем неактивные сессии
            for ticket_id in sessions_to_remove:
                session = state.sessions_by_ticket[ticket_id]
                if session.session_id in state.sessions_by_id:
                    del state.sessions_by_id[session.session_id]
                del state.sessions_by_ticket[ticket_id]
                logger.debug(f"[HOUSEKEEPING] Cleaned up inactive session: ticket_id={ticket_id}")
            
            if sessions_to_remove:
                logger.info(f"[HOUSEKEEPING] Cleaned up {len(sessions_to_remove)} inactive sessions")
            
            # Limit ticket_seen_message_ids size (max 10k IDs per ticket)
            max_ids_per_ticket = 10000
            trimmed_count = 0
            
            for ticket_id, seen_ids in list(state.ticket_seen_message_ids.items()):
                if len(seen_ids) > max_ids_per_ticket:
                    # Keep only last N IDs (FIFO)
                    state.ticket_seen_message_ids[ticket_id] = set(list(seen_ids)[-max_ids_per_ticket:])
                    trimmed_count += 1
                    logger.debug(f"[HOUSEKEEPING] Trimmed ticket_seen_message_ids: ticket_id={ticket_id}")
            
            if trimmed_count > 0:
                logger.info(f"[HOUSEKEEPING] Trimmed {trimmed_count} ticket_seen_message_ids caches")

        except Exception as e:
            logger.error(f"[HOUSEKEEPING] Cleanup error: {e}", exc_info=True)


async def artifacts_expired_cleanup_task(app: web.Application):
    """
    Этап 7.2: периодическое удаление истёкших артефактов (expires_at < NOW())
    и соответствующих файлов на диске.
    """
    try:
        from app.db import get_session
        from app.repos import ArtifactsRepo
    except ImportError:
        logger.warning("[ARTIFACTS_CLEANUP] DB not available, task disabled")
        return
    logger.info("[ARTIFACTS_CLEANUP] Task started")
    while True:
        try:
            await asyncio.sleep(ARTIFACTS_CLEANUP_INTERVAL_SEC)
            async with get_session() as session:
                repo = ArtifactsRepo(session)
                expired = await repo.delete_expired()
                for a in expired:
                    fp = UPLOAD_DIR / a.storage_path
                    if fp.exists():
                        try:
                            fp.unlink()
                            logger.debug(f"[ARTIFACTS_CLEANUP] Deleted file {a.storage_path}")
                        except OSError as e:
                            logger.warning(f"[ARTIFACTS_CLEANUP] Failed to unlink {fp}: {e}")
                await session.commit()
                if expired:
                    logger.info(f"[ARTIFACTS_CLEANUP] Removed {len(expired)} expired artifact(s)")
        except asyncio.CancelledError:
            logger.info("[ARTIFACTS_CLEANUP] Task cancelled")
            break
        except Exception as e:
            logger.error(f"[ARTIFACTS_CLEANUP] Error: {e}", exc_info=True)



def _endpoint_operation_ui_publisher(state: StateManager):
    """Build the post-commit UI publication callback for Endpoint facades."""

    publisher = UiPublisherImpl(state)

    async def publish(operation_id: str) -> None:
        # Called only by EndpointOperationReconciler after its store commit.
        async with get_session() as session:
            operation = await OperationsRepo(session).get_by_operation_id(operation_id)
        if operation is not None:
            await publisher.push_operation_updated(operation)

    return publish


async def on_startup(app: web.Application):
    """
    Обработчик события запуска приложения.
    Инициализирует подключение к базе данных.
    """
    validate_security_config()
    if ENABLE_DB_PERSISTENCE:
        try:
            await init_db(DATABASE_URL)
            logger.success("✅ Database initialized successfully")
            from tickets.web_push import load_push_config
            from app.services.web_push_dispatcher import WebPushDispatcher
            push_config = load_push_config()
            if push_config is not None:
                dispatcher = WebPushDispatcher(push_config)
                dispatcher.start()
                app["web_push_dispatcher"] = dispatcher
            from mail_service.config import load_config as load_mail_config
            from web_api.mail_handlers import CONFIG_KEY as MAIL_CONFIG_KEY
            try:
                mail_config = load_mail_config()
                if mail_config is not None:
                    from mail_service.worker import MailWorker
                    mail_worker = MailWorker(mail_config, get_session_maker())
                    mail_worker.start()
                    app["mail_worker"] = mail_worker
                    app[MAIL_CONFIG_KEY] = mail_config
            except Exception:
                logger.error("Koordinata mail could not start")
            from mail_service.inbound_transport import load_inbound_config
            try:
                inbound_config = load_inbound_config()
            except ValueError:
                logger.error("Koordinata inbound mail configuration is invalid")
            else:
                if inbound_config is not None:
                    from mail_service.inbound_worker import InboundMailWorker
                    inbound_worker = InboundMailWorker(inbound_config, get_session_maker(), state=app["state"])
                    app["inbound_mail_worker"] = inbound_worker
                    inbound_worker.start()
            from app.db.engine import get_engine
            from vk_teams.config import SETTINGS_KEY, load_settings
            from vk_teams.runner import RUNNER_KEY, VkTeamsRunner
            try:
                vk_settings = load_settings(SERVER_PUBLIC_BASE_URL, secure_browser_session=WEB_SESSION_COOKIE_SECURE)
            except ValueError:
                logger.error("VK Teams configuration is invalid; integration disabled")
            else:
                if vk_settings is not None:
                    app[SETTINGS_KEY] = vk_settings
                    vk_runner = VkTeamsRunner(vk_settings, get_engine(), get_session_maker(), request_state=app["state"])
                    app[RUNNER_KEY] = vk_runner
                    vk_runner.start()
            
            # PR#7: Start operation watchdog (Этап 5: set_app для advance_after_terminal при timeout)
            logger.info("⏰ Starting operation watchdog...")
            watchdog = get_watchdog()
            watchdog.set_app(app)
            await watchdog.start()
            app['operation_watchdog'] = watchdog
            logger.success("✅ Operation watchdog started")

            # Endpoint diagnostic reconciliation is isolated from the legacy
            # outbox: it exists only for the explicit external/endpoint cutover.
            if (
                ENDPOINT_PORT_MODE == "external"
                and ENDPOINT_DIAGNOSTIC_EXECUTION_MODE == "endpoint"
            ):
                from app.services.endpoint_operation_reconciler import (
                    EndpointOperationReconciler,
                    EndpointOperationReconcilerRunner,
                    SqlAlchemyEndpointOperationReconcileStore,
                )
                from domain_ports.container import DomainPortContainer

                runner = EndpointOperationReconcilerRunner(
                    EndpointOperationReconciler(
                        endpoint_port=DomainPortContainer.from_config().endpoint,
                        store=SqlAlchemyEndpointOperationReconcileStore(get_session_maker()),
                        mode=ENDPOINT_PORT_MODE,
                        diagnostic_execution_mode=ENDPOINT_DIAGNOSTIC_EXECUTION_MODE,
                        owner="helpdesk-endpoint-reconciler",
                        publish_after_commit=_endpoint_operation_ui_publisher(app["state"]),
                    ),
                    interval_seconds=ENDPOINT_OPERATION_RECONCILE_INTERVAL_SECONDS,
                    batch_size=ENDPOINT_OPERATION_RECONCILE_BATCH_SIZE,
                )
                runner.start()
                app["endpoint_operation_reconciler"] = runner
                logger.success("✅ Endpoint operation reconciler started")

                from app.services.endpoint_tool_reconciler import EndpointToolReconciler, EndpointToolReconcilerRunner
                ports = DomainPortContainer.from_config()
                tool_runner = EndpointToolReconcilerRunner(EndpointToolReconciler(
                    endpoint_port=ports.endpoint, modules_port=ports.endpoint_modules,
                    session_factory=get_session_maker()), interval_seconds=ENDPOINT_OPERATION_RECONCILE_INTERVAL_SECONDS,
                    batch_size=ENDPOINT_OPERATION_RECONCILE_BATCH_SIZE)
                tool_runner.start()
                app["endpoint_tool_reconciler"] = tool_runner

            # Этап 2: Ticket SLA Watchdog (breach + reminders)
            from app.services.ticket_sla_watchdog import get_ticket_sla_watchdog
            sla_watchdog = get_ticket_sla_watchdog(state=app['state'])
            await sla_watchdog.start()
            app['ticket_sla_watchdog'] = sla_watchdog
            logger.success("✅ Ticket SLA watchdog started")

            # Close expired requester confirmations after TICKET_AUTO_CLOSE_HOURS.
            from app.services.ticket_auto_close_watchdog import get_ticket_auto_close_watchdog
            auto_close_watchdog = get_ticket_auto_close_watchdog(state=app['state'])
            await auto_close_watchdog.start()
            app['ticket_auto_close_watchdog'] = auto_close_watchdog
            logger.success("✅ Ticket auto-close watchdog started")

            # Этап 6: Playbook Scheduler (deferred runs)
            from app.services.playbook_scheduler import get_playbook_scheduler
            pb_scheduler = get_playbook_scheduler()
            pb_scheduler.set_app(app)
            await pb_scheduler.start()
            app['playbook_scheduler'] = pb_scheduler
            logger.success("✅ Playbook scheduler started")

            from app.services.quality_snapshot_scheduler import get_quality_snapshot_scheduler
            quality_snapshot_scheduler = get_quality_snapshot_scheduler()
            await quality_snapshot_scheduler.start()
            app['quality_snapshot_scheduler'] = quality_snapshot_scheduler
            logger.success("✅ Quality snapshot scheduler started")

            from app.services.problem_candidate_scheduler import get_problem_candidate_scheduler
            problem_candidate_scheduler = get_problem_candidate_scheduler()
            await problem_candidate_scheduler.start()
            app['problem_candidate_scheduler'] = problem_candidate_scheduler
            logger.success("✅ Problem candidate scheduler initialized")

            from observer.runtime import ObserverRefreshRuntime

            observer_refresh_runtime = ObserverRefreshRuntime()
            await observer_refresh_runtime.start()
            bind_app_value(
                app,
                key=OBSERVER_REFRESH_RUNTIME_APP_KEY,
                legacy_name="observer_refresh_runtime",
                value=observer_refresh_runtime,
            )
            logger.success("✅ Observer refresh runtime started")

            from observer.runtime_snapshot_writer import ServerRuntimeSnapshotWriter

            runtime_snapshot_writer = ServerRuntimeSnapshotWriter(app)
            await runtime_snapshot_writer.start()
            app["runtime_snapshot_writer"] = runtime_snapshot_writer
            logger.success("✅ Server runtime snapshot writer started")

        except Exception as e:
            logger.error(f"❌ Failed to initialize database: {e}")
            if is_strict_runtime_mode():
                raise
            logger.warning("⚠️  Server will run WITHOUT database persistence (in-memory only)")
            # Don't crash the server - continue without DB
    else:
        logger.info("ℹ️  Database persistence disabled (ENABLE_DB_PERSISTENCE=false)")
        logger.warning("⚠️  Phase C device outbox will NOT work without database")
    
    # Phase G2: Start housekeeping cleanup task
    logger.info("🧹 Starting housekeeping cleanup task...")
    app['housekeeping_task'] = asyncio.create_task(housekeeping_cleanup_task(app))
    logger.success("✅ Housekeeping cleanup task started")

    # Этап 7.2: фоновая очистка истёкших артефактов
    if ENABLE_DB_PERSISTENCE:
        logger.info("🧹 Starting artifacts expired cleanup task...")
        app['artifacts_cleanup_task'] = asyncio.create_task(artifacts_expired_cleanup_task(app))
        from registry.inventory_binding_refresh import run_inventory_link_refresh
        app["inventory_link_refresh_task"] = asyncio.create_task(run_inventory_link_refresh())
        logger.success("✅ Artifacts cleanup task started")


async def on_cleanup(app: web.Application):
    """
    Обработчик события остановки приложения.
    Закрывает подключение к базе данных.
    """
    if "inventory_link_refresh_task" in app:
        refresh_task = app["inventory_link_refresh_task"]
        refresh_task.cancel()
        try:
            await refresh_task
        except asyncio.CancelledError:
            pass
    if "inbound_mail_worker" in app:
        await app["inbound_mail_worker"].stop()
    if "mail_worker" in app:
        await app["mail_worker"].stop()
    if "web_push_dispatcher" in app:
        await app["web_push_dispatcher"].stop()
    from vk_teams.runner import RUNNER_KEY
    vk_runner = app.get(RUNNER_KEY)
    if vk_runner is not None:
        await vk_runner.stop()
    if 'runtime_snapshot_writer' in app:
        logger.info("⏹️ Stopping server runtime snapshot writer...")
        await app['runtime_snapshot_writer'].stop()
        logger.success("✅ Server runtime snapshot writer stopped")

    # Этап 7.2: Stop artifacts cleanup task
    if 'artifacts_cleanup_task' in app:
        logger.info("⏹️ Stopping artifacts cleanup task...")
        app['artifacts_cleanup_task'].cancel()
        try:
            await app['artifacts_cleanup_task']
        except asyncio.CancelledError:
            pass
        logger.success("✅ Artifacts cleanup task stopped")

    # Phase G2: Stop housekeeping cleanup task
    if 'housekeeping_task' in app:
        logger.info("⏹️ Stopping housekeeping cleanup task...")
        app['housekeeping_task'].cancel()
        try:
            await app['housekeeping_task']
        except asyncio.CancelledError:
            pass
        logger.success("✅ Housekeeping cleanup task stopped")
    
    # PR#7: Stop operation watchdog
    if "endpoint_operation_reconciler" in app:
        logger.info("⏹️ Stopping Endpoint operation reconciler...")
        await app["endpoint_operation_reconciler"].stop()
        logger.success("✅ Endpoint operation reconciler stopped")

    if "endpoint_tool_reconciler" in app:
        await app["endpoint_tool_reconciler"].stop()

    if 'operation_watchdog' in app:
        logger.info("⏹️ Stopping operation watchdog...")
        await app['operation_watchdog'].stop()
        logger.success("✅ Operation watchdog stopped")
    
    # Этап 2: Stop ticket SLA watchdog
    if 'ticket_sla_watchdog' in app:
        logger.info("⏹️ Stopping ticket SLA watchdog...")
        await app['ticket_sla_watchdog'].stop()
        logger.success("✅ Ticket SLA watchdog stopped")

    # Stage 3: Stop ticket auto-close watchdog
    if 'ticket_auto_close_watchdog' in app:
        logger.info("⏹️ Stopping ticket auto-close watchdog...")
        await app['ticket_auto_close_watchdog'].stop()
        logger.success("✅ Ticket auto-close watchdog stopped")

    # Этап 6: Stop playbook scheduler
    if 'playbook_scheduler' in app:
        logger.info("⏹️ Stopping playbook scheduler...")
        await app['playbook_scheduler'].stop()
        logger.success("✅ Playbook scheduler stopped")

    if 'quality_snapshot_scheduler' in app:
        logger.info("⏹️ Stopping quality snapshot scheduler...")
        await app['quality_snapshot_scheduler'].stop()
        logger.success("✅ Quality snapshot scheduler stopped")

    if 'problem_candidate_scheduler' in app:
        logger.info("⏹️ Stopping problem candidate scheduler...")
        await app['problem_candidate_scheduler'].stop()
        logger.success("✅ Problem candidate scheduler stopped")

    observer_refresh_runtime = app._state.get(OBSERVER_REFRESH_RUNTIME_APP_KEY)
    if observer_refresh_runtime is not None:
        logger.info("⏹️ Stopping observer refresh runtime...")
        await observer_refresh_runtime.stop()
        logger.success("✅ Observer refresh runtime stopped")

    if ENABLE_DB_PERSISTENCE:
        try:
            await shutdown_db()
        except Exception as e:
            logger.error(f"❌ Error during database shutdown: {e}")


def create_app() -> web.Application:
    """
    Создаёт и конфигурирует экземпляр приложения.
    
    Returns:
        Настроенный экземпляр aiohttp.web.Application
    """
    # Создаём приложение
    app = web.Application()
    
    # Инициализируем глобальное состояние
    state = StateManager()
    
    # Сохраняем state в app для доступа из обработчиков
    bind_app_value(app, key=STATE_APP_KEY, legacy_name="state", value=state)
    
    # Регистрируем lifecycle hooks
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    
    # КРИТИЧНО: Регистрируем request/auth middleware ПЕРЕД маршрутами
    from auth.middleware import auth_middleware, request_id_middleware
    app.middlewares.append(request_id_middleware)
    app.middlewares.append(safe_oidc_callback_errors)
    app.middlewares.append(auth_middleware)
    
    # Регистрируем маршруты
    setup_routes(app)
    
    # Артефакты (скриншоты, видео) — только через защищённый GET /api/artifacts/{id}/download.
    # Публичная раздача /uploads/ отключена (этап 1 плана скриншот/запись экрана).
    # app.router.add_static('/uploads/', path=UPLOAD_DIR, name='uploads')
    
    return app


def main():
    """Главная точка входа приложения."""
    _configure_utf8_stdio()
    # Настраиваем логирование
    logger.remove()  # Удаляем стандартный обработчик
    logger.add(
        sys.stderr,
        level=LOG_LEVEL,
        format=LOG_FORMAT
    )
    logger.add(capture_loguru_message, level="WARNING")
    
    logger.info(f"📁 Server data root: {SERVER_DATA_ROOT.absolute()}")
    # Создаём папку для загрузок, если её нет
    logger.info(f"📁 Папка загрузок: {UPLOAD_DIR.absolute()}")
    
    # Баннер при запуске
    logger.info("=" * 70)
    logger.info("🚀 Helpdesk server")
    logger.info(f"📡 WebSocket (UI): ws://{SERVER_HOST}:{SERVER_PORT}/ws_ui")
    logger.info(f"🌐 Web Interface: http://{SERVER_HOST}:{SERVER_PORT}/app")
    logger.info(f"🔧 Admin Panel: http://{SERVER_HOST}:{SERVER_PORT}/app/admin")
    logger.info(f"📋 Tickets: http://{SERVER_HOST}:{SERVER_PORT}/app/tickets")
    logger.info(f"🔧 API: http://{SERVER_HOST}:{SERVER_PORT}/api/")
    logger.info(f"📤 File Upload: http://{SERVER_HOST}:{SERVER_PORT}/api/upload")
    logger.info(f"📂 Uploaded Files: http://{SERVER_HOST}:{SERVER_PORT}/uploads/")
    logger.info("=" * 70)
    
    if ENABLE_DB_PERSISTENCE:
        logger.info("🗄️  Database: PostgreSQL (async)")
        db_host = DATABASE_URL.split('@')[-1].split('/')[0] if '@' in DATABASE_URL else '127.0.0.1'
        logger.info(f"   Host: {db_host}")
        logger.info("   Features: Job events persistence + UI replay")
    else:
        logger.info("🗄️  Database: DISABLED (in-memory only)")
    
    logger.info("=" * 70)
    
    logger.info("✅ Структура модулей:")
    logger.info("   📦 config.py - Конфигурация")
    logger.info("   📦 models.py - Модели данных")
    logger.info("   📦 utils.py - Утилиты")
    logger.info("   📦 state_manager.py - Управление состоянием")
    logger.info("   📦 routes.py - Регистрация маршрутов")
    logger.info("   📂 auth/ - Аутентификация")
    logger.info("   📂 tickets/ - Система тикетов")
    logger.info("   📂 endpoint_adapter/ - Endpoint integration")
    logger.info("   📂 websocket/ - Browser UI transport")
    logger.info("   📂 uploads/ - Загрузка файлов")
    logger.info("   📂 static_pages/ - HTML страницы")
    logger.info("   📂 api/ - Дополнительные API")
    logger.info("=" * 70)
    
    logger.warning("⚠️  ВНИМАНИЕ: Некоторые модули содержат упрощенные реализации.")
    logger.warning("    Runtime legacy-path уже удалён; ориентируйтесь на CODEMAP и актуальные docs.")
    logger.warning("    Перед release обязателен green baseline: verify_workspace + pytest + CI artifact.")
    logger.info("=" * 70)
    
    # Создаём и запускаем приложение
    app = create_app()
    observability = configure_sentry(app)
    try:
        web.run_app(app, host=SERVER_HOST, port=SERVER_PORT, access_log_class=QuerySafeAccessLogger)
    finally:
        observability.close()


if __name__ == '__main__':
    main()
