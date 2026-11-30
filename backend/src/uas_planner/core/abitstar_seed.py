"""Apply one OMPL process seed per ABIT* planning request."""

from importlib.metadata import PackageNotFoundError, version
from multiprocessing import get_context
from secrets import randbelow
from time import perf_counter

MAX_SEED = 2**32 - 1
WORKER_TIMEOUT_S = 305


def validate_seed(seed, algorithm):
    if seed is None:
        return
    if algorithm != "abitstar":
        raise ValueError("Random seed is available for ABIT* only.")
    if type(seed) is not int or not 1 <= seed <= MAX_SEED:
        raise ValueError(f"Random seed must be an integer from 1 to {MAX_SEED}.")


def uses_seeded_worker(algorithm, seed):
    from uas_planner.storage.logbook import active_run

    validate_seed(seed, algorithm)
    return algorithm == "abitstar" and (seed is not None or active_run() is not None)


def _worker(connection, acknowledged, stop, target, args, kwargs, seed, supports_cancel):
    try:
        try:
            from ompl import geometric, util

            if not hasattr(geometric, "ABITstar"):
                raise ImportError("OMPL lacks ABITstar; install the documented patched build.")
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
        connection.send(("result", target(*args, **kwargs)))
    except (ValueError, KeyError, TypeError) as error:
        connection.send(("invalid", str(error)))
    except Exception as error:
        connection.send(("error", f"{type(error).__name__}: {error}"))
    finally:
        connection.close()


def seeded_call(target, args, kwargs, seed, *, cancel=None, supports_cancel=False):
    from uas_planner.core.abitstar import _load_ompl
    from uas_planner.storage.logbook import active_run

    capture = active_run()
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
    try:
        _load_ompl()
    except (ImportError, OSError) as exc:
        # Preserve ordinary validation and status when the optional planner is absent.
        update(status="not_applied", reason=str(exc))
        payload = target(*args, **kwargs, **({"cancel": cancel} if supports_cancel else {}))
        payload["randomness"] = {**payload.get("randomness", {}), **state, "seed_supported": False}
        return payload
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    acknowledged, stop = context.Event(), context.Event()
    process = context.Process(
        target=_worker,
        args=(sender, acknowledged, stop, target, args, kwargs, selected, supports_cancel),
    )
    start = perf_counter()
    try:
        process.start()
        sender.close()
        while perf_counter() - start < WORKER_TIMEOUT_S:
            if cancel is not None and cancel():
                stop.set()
            if not receiver.poll(0.05):
                if process.is_alive():
                    continue
                break
            try:
                kind, payload = receiver.recv()
            except EOFError:
                break
            if kind == "seed":
                applied_seed, runtime = payload
                update(status="applied", applied_seed=applied_seed, ompl_version=runtime)
                acknowledged.set()
                continue
            if kind == "result":
                payload["randomness"] = {
                    **payload.get("randomness", {}),
                    **state,
                    "seed_supported": True,
                }
                return payload
            update(
                status=state["status"] if state["applied_seed"] else "not_applied", reason=payload
            )
            if kind == "invalid":
                raise ValueError(payload)
            if kind == "unavailable":
                return {
                    "status": "planner_unavailable",
                    "algorithm": "abitstar",
                    "exact": False,
                    "geometry": None,
                    "message": payload,
                    "runtime_ms": (perf_counter() - start) * 1000,
                    "randomness": {**state, "seed_supported": False},
                }
            raise RuntimeError(payload)
        reason = "ABIT* worker exited without returning a result."
        if process.is_alive():
            reason = "ABIT* worker exceeded the request deadline."
        update(status=state["status"] if state["applied_seed"] else "not_applied", reason=reason)
        return {
            "status": "resource_limit",
            "algorithm": "abitstar",
            "exact": False,
            "geometry": None,
            "message": reason,
            "runtime_ms": (perf_counter() - start) * 1000,
            "randomness": {**state, "seed_supported": state["applied_seed"] is not None},
        }
    finally:
        sender.close()
        receiver.close()
        if process.pid is not None:
            process.join(0.25)
            if process.is_alive():
                process.terminate()
                process.join()
        process.close()
