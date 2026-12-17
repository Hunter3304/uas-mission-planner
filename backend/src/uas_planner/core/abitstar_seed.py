"""Supervise a fresh OMPL process for each ABIT* solve."""

import logging
import sys
from contextlib import ExitStack, chdir, contextmanager, nullcontext
from contextvars import ContextVar
from importlib.metadata import PackageNotFoundError, version
from multiprocessing import get_context
from multiprocessing.connection import wait
from pathlib import Path
from pickle import PicklingError
from secrets import randbelow
from tempfile import TemporaryDirectory
from time import perf_counter

MAX_SEED = 2**32 - 1
WORKER_TIMEOUT_S = 305
POLL_S = 0.05
STOP_GRACE_S = 0.2
SEARCH_GRACE_S = 10
NATIVE_LOG_LIMIT = 65536
_request_seed = ContextVar("abitstar_request_seed", default=None)
_logger = logging.getLogger(__name__)


def validate_seed(seed, algorithm):
    if seed is None:
        return
    if algorithm != "abitstar":
        raise ValueError("Random seed is available for ABIT* only.")
    if type(seed) is not int or not 1 <= seed <= MAX_SEED:
        raise ValueError(f"Random seed must be an integer from 1 to {MAX_SEED}.")


@contextmanager
def request_seed(algorithm, seed):
    """Keep the request's seed consistent across automatic-duration passes."""
    validate_seed(seed, algorithm)
    if algorithm != "abitstar":
        yield
        return
    token = _request_seed.set((seed, seed if seed is not None else randbelow(MAX_SEED) + 1))
    try:
        yield
    finally:
        _request_seed.reset(token)


@contextmanager
def _native_file_log(util, path):
    # OMPL opens a narrow C filename. Use an ASCII basename even in a Unicode temp directory.
    with chdir(path.parent):
        handler = util.OutputHandlerFile(path.name)
    util.useOutputHandler(handler)
    try:
        yield
    finally:
        util.restorePreviousOutputHandler()


def _replay_native_log(path):
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            text = stream.read(NATIVE_LOG_LIMIT + 1)
    except OSError as error:
        _logger.warning("Could not read the ABIT* worker log (%s)", error)
        return
    if text:
        suffix = "\n[ABIT* worker log truncated]" if len(text) > NATIVE_LOG_LIMIT else ""
        _logger.warning("%s%s", text[:NATIVE_LOG_LIMIT].rstrip(), suffix)


def _worker(
    connection,
    acknowledged,
    stop,
    target,
    args,
    kwargs,
    seed,
    report_phases,
    supports_cancel,
    remote_constraints,
    log_path,
):
    def report_phase(phase):
        connection.send(("phase", phase))

    def check_constraints(coordinates):
        connection.send(("constraint", coordinates))
        value, error = connection.recv()
        if error is not None:
            if error == "timeout":
                raise TimeoutError(value)
            raise RuntimeError(value)
        return value

    try:
        try:
            report_phase("import")
            from ompl import geometric, util

            if not hasattr(geometric, "ABITstar"):
                raise ImportError("OMPL lacks ABITstar; install the documented patched build.")
        except (ImportError, OSError, AttributeError) as error:
            connection.send(("unavailable", str(error)))
            return
        report_phase("logging")
        with _native_file_log(util, log_path) if log_path is not None else nullcontext():
            try:
                report_phase("seed")
                util.setLogLevel(util.LogLevel.LOG_WARN)
                util.RNG.setSeed(seed)
                if util.RNG.getSeed() != seed:
                    raise RuntimeError("Native OMPL did not apply the requested seed.")
            except (ImportError, OSError, AttributeError) as error:
                connection.send(("unavailable", str(error)))
                return
            try:
                runtime = version("ompl")
            except PackageNotFoundError:
                runtime = None
            connection.send(("seed", (seed, runtime)))
            if not acknowledged.wait(WORKER_TIMEOUT_S):
                return
            if supports_cancel:
                kwargs["cancel"] = stop.is_set
            if report_phases:
                kwargs["report_phase"] = report_phase
            if remote_constraints:
                kwargs["constraint_check"] = check_constraints
            report_phase("preparation")
            connection.send(("result", target(*args, **kwargs)))
    except Exception as error:
        connection.send(("error", f"{type(error).__name__}: {error}"))
    finally:
        connection.close()


def seeded_call(
    target,
    args,
    kwargs,
    seed,
    *,
    cancel=None,
    supports_cancel=False,
    report_phases=False,
    search_budget_s=None,
    request_deadline=None,
    constraint_check=None,
):
    from uas_planner.storage.logbook import active_run

    validate_seed(seed, "abitstar")
    capture = active_run()
    scoped = _request_seed.get()
    if seed is None and scoped is not None:
        seed, selected = scoped
    else:
        selected = seed if seed is not None else randbelow(MAX_SEED) + 1
    state = {
        "requested_seed": seed,
        "selected_seed": selected,
        "applied_seed": None,
        "source": "manual" if seed is not None else "generated",
        "status": "pending",
    }

    def update(**values):
        state.update(values)
        if capture is not None:
            capture.seed(dict(state))

    update()
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=True)
    acknowledged, stop = context.Event(), context.Event()
    process = None
    resources = ExitStack()
    start = perf_counter()
    deadline = start + WORKER_TIMEOUT_S
    if request_deadline is not None:
        deadline = min(deadline, request_deadline)
    phase, cancelled_at, reply = "startup", None, None
    connected = True

    def failure(status, reason, exit_code=None):
        update(status="applied" if state["applied_seed"] else "not_applied", reason=reason)
        return {
            "status": status,
            "algorithm": "abitstar",
            "exact": False,
            "geometry": None,
            "message": reason,
            "runtime_ms": (perf_counter() - start) * 1000,
            "randomness": {**state, "seed_supported": state["applied_seed"] is not None},
            "native_worker": {"phase": phase, "exit_code": exit_code},
        }

    try:
        try:
            log_path = None
            if sys.platform == "win32":
                directory = resources.enter_context(TemporaryDirectory(prefix="uas-abitstar-"))
                log_path = Path(directory) / "ompl.log"
                log_path.touch(exist_ok=False)
                resources.callback(_replay_native_log, log_path)
            process = context.Process(
                target=_worker,
                args=(
                    sender,
                    acknowledged,
                    stop,
                    target,
                    args,
                    kwargs,
                    selected,
                    report_phases,
                    supports_cancel,
                    constraint_check is not None,
                    log_path,
                ),
            )
            process.start()
        except (OSError, RuntimeError, TypeError, AttributeError, PicklingError) as error:
            return failure("computational_failure", f"Could not start ABIT* worker: {error}")
        sender.close()
        while True:
            now = perf_counter()
            if cancelled_at is None and cancel is not None and cancel():
                cancelled_at = now
                stop.set()
            if cancelled_at is not None and now >= cancelled_at + STOP_GRACE_S:
                return failure("cancelled", f"ABIT* worker cancelled during {phase}.")
            if now >= deadline:
                return failure(
                    "resource_limit", f"ABIT* worker exceeded its deadline during {phase}."
                )
            if connected and wait([receiver], POLL_S):
                try:
                    kind, payload = receiver.recv()
                except (EOFError, BrokenPipeError):
                    connected = False
                    continue
                if kind == "phase":
                    phase = payload
                elif kind == "seed":
                    applied_seed, runtime = payload
                    update(status="applied", applied_seed=applied_seed, ompl_version=runtime)
                    if search_budget_s is not None:
                        deadline = min(deadline, perf_counter() + search_budget_s + SEARCH_GRACE_S)
                    acknowledged.set()
                elif kind == "constraint":
                    try:
                        checked = (constraint_check(payload), None)
                    except TimeoutError as error:
                        checked = (str(error), "timeout")
                    except Exception as error:
                        checked = (f"{type(error).__name__}: {error}", "error")
                    try:
                        receiver.send(checked)
                    except (EOFError, BrokenPipeError):
                        connected = False
                else:
                    reply = kind, payload
                continue
            if not connected:
                process.join(POLL_S)
            if process.exitcode is not None:
                break

        exit_code = process.exitcode
        if cancelled_at is not None and exit_code == 0:
            return failure("cancelled", f"ABIT* worker cancelled during {phase}.")
        if exit_code or reply is None:
            detail = f"{exit_code} (0x{exit_code & 0xFFFFFFFF:08x})"
            return failure(
                "computational_failure",
                f"ABIT* worker exited during {phase} with code {detail}.",
                exit_code,
            )
        kind, payload = reply
        if kind == "result":
            payload["randomness"] = {
                **payload.get("randomness", {}),
                **state,
                "seed_supported": True,
            }
            return payload
        if kind == "unavailable":
            return failure("planner_unavailable", payload)
        return failure("computational_failure", payload)
    finally:
        try:
            sender.close()
            receiver.close()
            if process is not None:
                if process.pid is not None and process.is_alive():
                    process.terminate()
                    process.join(1)
                    if process.is_alive():
                        process.kill()
                        process.join()
                process.close()
        finally:
            resources.close()
