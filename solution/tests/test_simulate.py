"""Whole groups under bad luck, thousands of times, and mistakes that must not get through."""
import pytest

from simulate import CALM, MISTAKES, STORM, World, first_broken


@pytest.mark.parametrize("size, runs", [(3, 3000), (5, 2000)])
def test_every_promise_holds(size, runs, record_property):
    found = first_broken(range(runs), size)             # it stops at the first broken promise
    record_property("runs", found[0] + 1 if found else runs)
    record_property("broken", str(found[1]) if found else 0)
    assert found is None


@pytest.mark.parametrize("mistake", MISTAKES)
def test_every_mistake_is_found(mistake, record_property):
    run, broken = first_broken(range(3000), 3, **MISTAKES[mistake]) or pytest.fail("not found")
    record_property("run", run)
    record_property("the broken promise", str(broken))
    with pytest.raises(type(broken), match=str(broken).split(",")[0]):      # and the number brings it back
        World(run, 3, **MISTAKES[mistake]).play()


def test_a_number_is_a_story():
    stories = [[], []]
    for story in stories:
        World(17, 5, tell=story.append).play()
    assert stories[0] == stories[1] and len(stories[0]) > 20


def test_the_storm_does_something():
    """A simulator in which nothing happens finds nothing. So count."""
    told = []
    worlds = [World(run, 3, tell=told.append) for run in range(100)]
    for world in worlds:
        world.play()
        assert world.now < STORM + CALM / 2
    for what in ["crashes", "freezes", "split", "whole again", "now a leader", "is asked for"]:
        assert sum(what in line for line in told) > 100, what
    assert sum(len(world.agreed) for world in worlds) > 500
