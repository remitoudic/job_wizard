import asyncio
import json
import logging
from typing import AsyncGenerator, Dict, Any, Set, Optional
import psycopg
from psycopg import sql
from app.core.config import settings
import logfire

logger = logging.getLogger(__name__)

# Wake the LISTEN loop periodically so dead connections are detected/reconnected.
LISTEN_TIMEOUT_SECONDS = 30.0
# How often SSE generators poll DB when no live NOTIFY arrives.
SSE_POLL_SECONDS = 5.0


class PubSubManager:
    """
    Manages a single PostgreSQL connection for LISTEN/NOTIFY.
    Distributes events to all active SSE subscribers.
    """

    def __init__(self):
        self.channel = "job_wizard_notifications"
        self._listeners: Set[asyncio.Queue] = set()
        self._conn: Optional[psycopg.AsyncConnection] = None
        self._task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self):
        """Start the background listener task."""
        if self._running:
            return

        self._running = True
        self._task = asyncio.create_task(self._listen_loop())
        logger.info(f"PubSubManager started listening on channel: {self.channel}")

    async def stop(self):
        """Stop the background listener task."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        if self._conn:
            await self._conn.close()

        logger.info("PubSubManager stopped")

    async def _get_conn(self) -> psycopg.AsyncConnection:
        """Create a new async connection with TCP keepalives."""
        # Convert DATABASE_URL if it has the +psycopg or +psycopg2 prefix
        # psycopg.connect prefers standard postgresql://
        url = settings.DATABASE_URL
        if "+psycopg2" in url:
            url = url.replace("+psycopg2", "")
        elif "+psycopg" in url:
            url = url.replace("+psycopg", "")

        return await psycopg.AsyncConnection.connect(
            url,
            autocommit=True,
            prepare_threshold=None,  # Recommended for persistent connections
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=3,
        )

    async def _listen_loop(self):
        """Infinite loop to handle incoming NOTIFY events with keepalive."""
        while self._running:
            try:
                self._conn = await self._get_conn()
                async with self._conn.cursor() as cur:
                    await cur.execute(
                        sql.SQL("LISTEN {channel}").format(
                            channel=sql.Identifier(self.channel)
                        )
                    )

                    logger.info(f"Postgres LISTEN established on {self.channel}")

                    while self._running:
                        # Timeout forces us to wake up and verify the connection
                        # is still alive; otherwise a silently-dead TCP session
                        # would leave SSE clients hung forever.
                        try:
                            async for notify in self._conn.notifies(
                                timeout=LISTEN_TIMEOUT_SECONDS
                            ):
                                try:
                                    payload = json.loads(notify.payload)
                                    for queue in list(self._listeners):
                                        await queue.put(payload)
                                except json.JSONDecodeError:
                                    logger.error(
                                        f"Failed to decode NOTIFY payload: {notify.payload}"
                                    )
                                except Exception as e:
                                    logger.error(
                                        f"Error distributing notification: {e}"
                                    )
                        except TimeoutError:
                            # No notifications within the window — keepalive probe.
                            await cur.execute("SELECT 1")
                            continue

                        # notifies() iterator ended (timeout without raising in
                        # some psycopg versions) — probe and resume listening.
                        await cur.execute("SELECT 1")

            except asyncio.CancelledError:
                raise
            except (psycopg.OperationalError, Exception) as e:
                logger.error(f"PubSub connection error: {e}. Retrying in 5s...")
                if self._conn:
                    try:
                        await self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                await asyncio.sleep(5)

    async def subscribe(self) -> AsyncGenerator[Dict[str, Any], None]:
        """Subscribe to the event stream."""
        queue: asyncio.Queue = asyncio.Queue()
        self._listeners.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._listeners.discard(queue)

    async def subscribe_with_poll(
        self, job_id: str, poll_seconds: float = SSE_POLL_SECONDS
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Subscribe to live NOTIFY events, falling back to DB polling when
        the LISTEN connection is stale or NOTIFY was missed.
        """
        queue: asyncio.Queue = asyncio.Queue()
        self._listeners.add(queue)
        last_status: Optional[str] = None
        try:
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=poll_seconds)
                    status = msg.get("status")
                    # Enrich truncated / text-stripped NOTIFY payloads from DB
                    if status in ("partial", "completed") and (
                        msg.get("truncated") or not msg.get("text")
                    ):
                        db_status = await self.get_job_status(job_id)
                        if db_status and db_status.get("payload"):
                            enriched = dict(db_status["payload"])
                            enriched.setdefault("status", db_status.get("status"))
                            enriched.setdefault("job_id", job_id)
                            msg = enriched
                            status = msg.get("status")
                    if status:
                        last_status = status
                    yield msg
                    if status in ("completed", "error"):
                        return
                except asyncio.TimeoutError:
                    db_status = await self.get_job_status(job_id)
                    if not db_status:
                        continue
                    status = db_status.get("status")
                    payload = db_status.get("payload") or {}
                    # Only emit when status advanced (or first poll with a known state)
                    if status and status != last_status:
                        last_status = status
                        # Ensure payload carries status/job_id for the frontend
                        if "status" not in payload:
                            payload = {**payload, "status": status}
                        if "job_id" not in payload:
                            payload = {**payload, "job_id": job_id}
                        yield payload
                        if status in ("completed", "error"):
                            return
        finally:
            self._listeners.discard(queue)

    def _serialize_notify_payload(self, payload: Dict[str, Any]) -> str:
        """Shrink payload to fit Postgres NOTIFY's ~8KB limit."""
        # Connected pages already have the primary letter. It is only needed when the
        # stored status is replayed.
        payload = {k: v for k, v in payload.items() if k != "primary"}
        serialized = json.dumps(payload)
        if len(serialized.encode("utf-8")) <= 7500:
            return serialized

        notify_payload = payload.copy()
        if notify_payload.get("status") == "alternative_ready":
            # Keep the single alternative text; drop the growing list.
            notify_payload.pop("alternatives", None)
        else:
            if "alternatives" in notify_payload:
                notify_payload["alternatives"] = [
                    {k: v for k, v in alt.items() if k != "text"}
                    for alt in notify_payload["alternatives"]
                ]
            if "text" in notify_payload:
                # Keep a short preview so the UI can still advance; full text
                # remains in JobStatus for SSE replay / DB poll fallback.
                text = notify_payload["text"]
                if isinstance(text, str) and len(text) > 500:
                    notify_payload["text"] = text
                    # Prefer dropping alternatives metadata before truncating text
                    notify_payload.pop("alternatives", None)
                    serialized = json.dumps(notify_payload)
                    if len(serialized.encode("utf-8")) > 7500:
                        notify_payload["text_preview"] = text[:1500]
                        notify_payload.pop("text", None)

        serialized = json.dumps(notify_payload)
        if len(serialized.encode("utf-8")) > 7500:
            # Last resort: status skeleton only
            skeleton = {
                "job_id": payload.get("job_id"),
                "status": payload.get("status"),
                "message": payload.get("message"),
                "source": payload.get("source"),
                "alternative_id": payload.get("alternative_id"),
                "truncated": True,
            }
            serialized = json.dumps(skeleton)
            logger.warning(
                "NOTIFY payload truncated to skeleton for job %s status=%s",
                payload.get("job_id"),
                payload.get("status"),
            )
        return serialized

    async def notify(self, payload: Dict[str, Any]):
        """Helper to send a NOTIFY event. Also persists the status to the database."""
        job_id = payload.get("job_id")
        status = payload.get("status")

        with logfire.span("PubSub Notify: {status}", status=status, job_id=job_id):
            # 1. Persist to Database for SSE Replay/Fallback
            if job_id and status:
                try:
                    from sqlmodel import Session
                    from app.core.db import engine
                    from database_pkg.models.job_status import JobStatus
                    from datetime import datetime

                    with Session(engine) as session:
                        # Try to get existing job status or create new one
                        job_status = session.get(JobStatus, job_id)
                        if not job_status:
                            job_status = JobStatus(
                                job_id=job_id, status=status, payload=payload
                            )
                        else:
                            job_status.status = status
                            job_status.payload = payload
                            job_status.updated_at = datetime.utcnow()

                        session.add(job_status)
                        session.commit()
                except Exception as db_err:
                    logger.error(f"Failed to persist job status for {job_id}: {db_err}")

            # 2. Send Real-time Notification
            try:
                serialized = self._serialize_notify_payload(payload)

                async with await self._get_conn() as conn:
                    await conn.execute(
                        sql.SQL("NOTIFY {channel}, {payload}").format(
                            channel=sql.Identifier(self.channel),
                            payload=sql.Literal(serialized),
                        )
                    )

                # 3. Also notify ephemeral listeners in this process
                for queue in list(self._listeners):
                    await queue.put(payload)
            except Exception as e:
                logger.error(f"Notification error for {job_id}: {e}")

    async def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the latest status for a job from the database."""
        try:
            from sqlmodel import Session, select
            from app.core.db import engine
            from database_pkg.models.job_status import JobStatus

            with Session(engine) as session:
                statement = select(JobStatus).where(JobStatus.job_id == job_id)
                result = session.exec(statement).first()
                if result:
                    return {
                        "job_id": result.job_id,
                        "status": result.status,
                        "payload": result.payload or {},
                    }
        except Exception as e:
            logger.error(f"Error fetching job status for {job_id}: {e}")
        return None


# Singleton instance
pubsub_manager = PubSubManager()
