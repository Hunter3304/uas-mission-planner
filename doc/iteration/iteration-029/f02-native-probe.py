"""Repeat native ABIT* lifecycles inside a disposable diagnostic process."""

import argparse
import gc
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from weakref import ref

import pytest

TEST_DIRECTORY = Path(__file__).resolve().parents[3] / "backend" / "tests"


def bare_solve(report, python_checker):
    from ompl import base, geometric

    space = base.RealVectorStateSpace(2)
    bounds = base.RealVectorBounds(2)
    bounds.setLow(-1)
    bounds.setHigh(1)
    space.setBounds(bounds)
    setup = geometric.SimpleSetup(space)
    info = setup.getSpaceInformation()
    if python_checker:
        setup.setStateValidityChecker(lambda _: True)
    # OMPL installs its C++ all-valid checker when none is provided.
    setup.setPlanner(geometric.ABITstar(info))
    start, goal = info.allocState(), info.allocState()
    start[0], start[1] = -0.5, 0
    goal[0], goal[1] = 0.5, 0
    setup.setStartAndGoalStates(start, goal, 1e-7)
    report("setup")
    setup.setup()
    report("solve")
    setup.solve(0.05)
    if not setup.getProblemDefinition().hasExactSolution():
        raise RuntimeError("The unobstructed native control did not reach its goal.")
    report("teardown")


def audited_case(report, weights):
    from test_regional_routing import (
        planner,
        test_pedestrian_routes_keep_exact_coordinates_and_weights,
    )
    from uas_planner.core import abitstar

    def direct_solve(grid, model, endpoints, *, request_deadline=None, **options):
        wrapper = abitstar.AbitPlanner(grid, model, endpoints, **options)
        wrapper.report_phase = report
        outcome = wrapper.run()
        report("teardown")
        del wrapper
        return outcome

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(abitstar, "plan_abitstar", direct_solve)
        test_pedestrian_routes_keep_exact_coordinates_and_weights(
            planner.__wrapped__(patch), patch, "abitstar", *weights
        )


def setup_only(report):
    from test_abitstar import fixture
    from uas_planner.core.abitstar import AbitPlanner

    wrapper = AbitPlanner(*fixture()[:3])
    wrapper.report_phase = report
    report("initialization")
    wrapper.initialize()
    report("teardown")
    reference = ref(wrapper)
    del wrapper
    if reference() is not None:
        raise RuntimeError("The initialized wrapper remained alive after release.")


@pytest.mark.parametrize("iteration", range(80))
@pytest.mark.parametrize("kind", ["wrapper", "bare", "quiet", "logger", "file"])
def test_native_output_capture(kind, iteration, monkeypatch, tmp_path):
    """Run this probe in a separate pytest process because fd capture can crash it."""
    from ompl import util

    def report(phase):
        print(f"round={iteration} phase={phase}", flush=True)

    if kind == "logger":
        handler = util.OutputHandlerSTD()
        handler.log("F02 capture probe", util.LogLevel.LOG_INFO, __file__, 1)
        handler.log("F02 capture probe", util.LogLevel.LOG_WARN, __file__, 1)
    elif kind == "file":
        from uas_planner.core.abitstar_seed import _native_file_log

        log_path = tmp_path / "ompl.log"
        with _native_file_log(util, log_path):
            util.OMPL_WARN("F02 file capture probe")
            bare_solve(report, python_checker=False)
        assert "F02 file capture probe" in log_path.read_text(encoding="utf-8")
    elif kind == "wrapper":
        monkeypatch.syspath_prepend(str(TEST_DIRECTORY))
        setup_only(report)
    elif kind == "quiet":
        util.noOutputHandler()
        try:
            bare_solve(report, python_checker=False)
        finally:
            util.restorePreviousOutputHandler()
    else:
        bare_solve(report, python_checker=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "case", choices=["native", "callback", "regional", "setup-only"]
    )
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()

    print(
        f"{platform.platform()} | Python {platform.python_version()} | OMPL {version('ompl')}"
    )
    print(
        f"case={args.case} rounds={args.rounds} seed={args.seed} gc={args.collect}",
        flush=True,
    )
    from ompl import util

    util.setLogLevel(util.LogLevel.LOG_ERROR)
    if args.seed is not None:
        util.RNG.setSeed(args.seed)
    print(f"applied_seed={util.RNG.getSeed()}", flush=True)
    sys.path.insert(0, str(TEST_DIRECTORY))
    weights = [(0.25, 1.75), (0, 2), (2, 0)]
    for number in range(1, args.rounds + 1):
        cases = weights if args.case == "regional" else [None]
        for pair in cases:

            def report(phase, number=number, pair=pair):
                print(f"round={number} weights={pair} phase={phase}", flush=True)

            if args.case == "regional":
                audited_case(report, pair)
            elif args.case == "setup-only":
                setup_only(report)
            else:
                bare_solve(report, python_checker=args.case == "callback")
            if args.collect:
                gc.collect()
            report("released")


if __name__ == "__main__":
    main()
