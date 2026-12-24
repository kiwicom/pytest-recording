import pytest
import requests
import vcr

from pytest_recording._vcr import load_cassette

VCR_VERSION = tuple(map(int, vcr.__version__.split(".")))


@pytest.mark.vcr
def test_no_cassette_vcr_used():
    """If pytest.mark.vcr is applied and there is no cassette - an exception happens."""
    with pytest.raises(vcr.errors.CannotOverwriteExistingCassetteException):
        requests.get("http://localhost/get")


@pytest.mark.parametrize("mode", ["none", "once"])
def test_require_all_played(testdir, get_response_cassette, ip_response_cassette, mode):
    testdir.makepyfile(
        f'''
import pytest
import requests

@pytest.mark.vcr(r"{get_response_cassette}", r"{ip_response_cassette}")
def test_partial():
    requests.get("http://httpbin.org/get")
'''
    )
    result = testdir.runpytest("--vcr-require-all-played", f"--record-mode={mode}")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*1 of 2 recorded interactions*test_partial.yaml*never replayed*"])


def test_require_all_played_new_cassette(testdir):
    testdir.makepyfile(
        """
        import pytest
        import requests

        @pytest.mark.vcr(record_mode="once")
        def test_first_recording(httpbin):
            requests.get(httpbin.url + "/get")
        """
    )
    testdir.runpytest("--vcr-require-all-played").assert_outcomes(passed=1)
    assert testdir.tmpdir.join("cassettes/test_require_all_played_new_cassette/test_first_recording.yaml").size()


def test_require_all_played_config(testdir, get_response_cassette):
    testdir.makepyfile(
        f'''
import pytest

pytestmark = pytest.mark.vcr(r"{get_response_cassette}")

@pytest.fixture
def vcr_config():
    return {{"require_all_played": True}}

def test_strict(vcr):
    vcr.play_counts[0] = 0

@pytest.mark.vcr(require_all_played=False)
def test_exempt():
    pass
'''
    )
    result = testdir.runpytest()
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines(["*1 of 1 recorded interactions*test_strict.yaml*never replayed*"])


@pytest.mark.parametrize(
    "ini_value, args, errors",
    [("true", (), 1), ("false", (), 0), ("false", ("--vcr-require-all-played",), 1)],
)
def test_require_all_played_ini(testdir, get_response_cassette, ini_value, args, errors):
    testdir.makeini(f"[pytest]\nvcr_require_all_played = {ini_value}")
    testdir.makepyfile(
        f'''
import pytest

pytestmark = pytest.mark.vcr(r"{get_response_cassette}")

@pytest.fixture
def vcr_config():
    return {{"filter_headers": ["authorization"]}}

def test_inherited():
    pass

@pytest.mark.vcr(require_all_played=False)
def test_marker_opt_out():
    pass

class TestOverride:
    @pytest.fixture
    def vcr_config(self):
        return {{"require_all_played": False}}

    def test_fixture_opt_out(self):
        pass
'''
    )
    result = testdir.runpytest("--strict-config", *args)
    result.assert_outcomes(passed=3, errors=errors)
    if errors:
        result.stdout.fnmatch_lines(["*1 of 1 recorded interactions*test_inherited.yaml*never replayed*"])


def test_require_all_played_marker(testdir, get_response_cassette):
    testdir.makepyfile(
        f'''
import pytest

pytestmark = pytest.mark.vcr(r"{get_response_cassette}")

def test_default():
    pass

@pytest.mark.vcr(require_all_played=True)
def test_strict():
    pass
'''
    )
    result = testdir.runpytest()
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines(["*1 of 1 recorded interactions*test_strict.yaml*never replayed*"])


def test_require_all_played_after_fixture_teardown(testdir, get_response_cassette):
    testdir.makepyfile(
        f'''
import pytest
import requests

@pytest.fixture
def vcr(vcr):
    yield vcr
    requests.get("http://httpbin.org/get")

@pytest.mark.vcr(r"{get_response_cassette}")
def test_cleanup(vcr):
    pass
'''
    )
    testdir.runpytest("--vcr-require-all-played").assert_outcomes(passed=1)


def test_require_all_played_strict_xpass(testdir, get_response_cassette):
    testdir.makepyfile(
        f'''
import pytest

@pytest.mark.vcr(r"{get_response_cassette}")
@pytest.mark.xfail(strict=True, raises=AssertionError)
def test_unexpected_pass():
    pass
'''
    )
    result = testdir.runpytest("--vcr-require-all-played")
    result.assert_outcomes(failed=1, errors=0)
    assert "[XPASS(strict)]" in result.stdout.str()


def test_require_all_played_exclusions(testdir, get_response_cassette):
    testdir.makepyfile(
        f'''
import pytest

pytestmark = pytest.mark.vcr(r"{get_response_cassette}")

@pytest.mark.vcr(require_all_played=False)
def test_opt_out():
    pass

@pytest.mark.vcr(record_mode="all")
def test_all():
    pass

@pytest.mark.vcr(record_mode="new_episodes")
def test_new_episodes():
    pass

def test_skip():
    pytest.skip()

def test_failure():
    pytest.fail("original failure")
'''
    )
    testdir.runpytest("--vcr-require-all-played").assert_outcomes(passed=3, skipped=1, failed=1)


def test_combine_cassettes(testdir, get_response_cassette, ip_response_cassette):
    testdir.makepyfile(
        f"""
import pytest
import requests

@pytest.mark.vcr(r"{get_response_cassette}")
@pytest.mark.vcr(r"{ip_response_cassette}")
def test_combined():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    assert requests.get("http://httpbin.org/ip").text == '{{"ip": true}}'

def test_no_vcr(httpbin):
    assert requests.get(httpbin.url + "/headers").status_code == 200
"""
    )
    result = testdir.runpytest()
    result.assert_outcomes(passed=2)


def test_combine_cassettes_module_level(testdir, get_response_cassette, ip_response_cassette):
    # When there there is a module-level mark and a test-level mark
    testdir.makepyfile(
        f"""
import pytest
import requests
import vcr

pytestmark = pytest.mark.vcr(r"{get_response_cassette}")

@pytest.mark.vcr(r"{ip_response_cassette}")
def test_combined():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    assert requests.get("http://httpbin.org/ip").text == '{{"ip": true}}'

def test_single_cassette():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    with pytest.raises(vcr.errors.CannotOverwriteExistingCassetteException):
        requests.get("http://httpbin.org/ip")
        """
    )
    # Then their cassettes are combined
    result = testdir.runpytest()
    result.assert_outcomes(passed=2)


def test_empty_module_mark(testdir, get_response_cassette):
    # When a module-level mark is empty
    testdir.makepyfile(
        f"""
import pytest
import requests
import vcr

pytestmark = pytest.mark.vcr()

@pytest.mark.vcr(r"{get_response_cassette}")
def test_combined():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
"""
    )
    # Then it is noop for tests that already have pytest.mark.vcr applied
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


def test_merged_kwargs(testdir, get_response_cassette):
    # When there are multiple pytest.mark.vcr with different kwargs
    testdir.makepyfile(
        f"""
import pytest
import requests

ORIGINAL = object()
OVERRIDDEN = object()

def before_request(request):
    return ORIGINAL

def override_before_request(request):
    return OVERRIDDEN


pytestmark = pytest.mark.vcr(before_record_request=before_request)

GET_CASSETTE = r"{get_response_cassette}"

@pytest.mark.vcr
def test_custom_path(vcr):
    assert vcr._before_record_request("mock") is ORIGINAL

@pytest.mark.vcr(before_record_request=override_before_request)
def test_custom_path_with_kwargs(vcr):
    assert vcr._before_record_request("mock") is OVERRIDDEN
    """
    )
    # Then each test function should have cassettes with merged kwargs
    result = testdir.runpytest()
    result.assert_outcomes(passed=2)


def test_single_kwargs(testdir):
    # When the closest vcr mark contains kwargs
    testdir.makepyfile(
        """
import pytest
import requests

def before_request(request):
    raise ValueError("Before")

@pytest.mark.vcr(before_record_request=before_request)
def test_single_kwargs():
    with pytest.raises(ValueError, match="Before"):
        requests.get("http://httpbin.org/get")

    """
    )
    # Then the VCR instance associated with the test function should get these kwargs
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


def test_multiple_cassettes_in_mark(testdir, get_response_cassette, ip_response_cassette):
    # When multiple cassettes are specified in pytest.mark.vcr
    testdir.makepyfile(
        f"""
import pytest
import requests

@pytest.mark.vcr(r"{get_response_cassette}", r"{ip_response_cassette}")
def test_custom_path():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    assert requests.get("http://httpbin.org/ip").text == '{{"ip": true}}'
    """
    )
    # Then they should be combined with each other
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


def test_repeated_cassettes(testdir, mocker, get_response_cassette):
    # When the same cassette is specified multiple times in the same mark or in different ones
    testdir.makepyfile(
        f"""
import pytest
import requests

CASSETTE = r"{get_response_cassette}"

pytestmark = [pytest.mark.vcr(CASSETTE)]

@pytest.mark.vcr(CASSETTE, CASSETTE)
def test_custom_path():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    """
    )
    # Then the cassette will be loaded only once
    # And will not produce any errors
    mocked_load_cassette = mocker.patch("pytest_recording._vcr.load_cassette", wraps=load_cassette)
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)
    # Default one + extra one
    assert mocked_load_cassette.call_count == 2


def test_class_mark(testdir, get_response_cassette, ip_response_cassette):
    # When pytest.mark.vcr is applied to a class
    testdir.makepyfile(
        f"""
import pytest
import requests

pytestmark = [pytest.mark.vcr(r"{get_response_cassette}")]

@pytest.mark.vcr(r"{ip_response_cassette}")
class TestSomething:

    @pytest.mark.vcr()
    def test_custom_path(self):
        assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
        assert requests.get("http://httpbin.org/ip").text == '{{"ip": true}}'
    """
    )
    # Then it should be combined with the other marks
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


def test_own_mark(testdir, get_response_cassette, create_file, ip_cassette):
    # When a test doesn't have its own mark
    testdir.makepyfile(
        f"""
import pytest
import requests

pytestmark = [pytest.mark.vcr(r"{get_response_cassette}")]


def test_own():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    assert requests.get("http://httpbin.org/ip").text == '{{"ip": true}}'
    """
    )
    create_file("cassettes/test_own_mark/test_own.yaml", ip_cassette)
    # Then it should use a cassette with a default name
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


@pytest.mark.parametrize("scope", ("function", "module", "session"))
def test_global_config(testdir, scope):
    # When there is a `vcr_config` fixture
    testdir.makepyfile(
        f"""
import pytest
import requests

EXPECTED = object()

@pytest.fixture(scope="{scope}")
def vcr_config():
    return {{"before_record_request": before_request}}

def before_request(request):
    return EXPECTED

@pytest.mark.vcr
def test_own(vcr):
    assert vcr._before_record_request("mock") is EXPECTED
    """
    )
    # Then its config values should be merged with test-specific ones
    result = testdir.runpytest("-s")
    result.assert_outcomes(passed=1)


def test_name_collision(testdir, create_file, ip_cassette, get_cassette):
    # When different test files contains tests with the same names
    testdir.makepyfile(
        test_a="""
import pytest
import requests

@pytest.mark.vcr
def test_feature():
    assert requests.get("http://httpbin.org/get").text == '{"get": true}'
    """
    )
    testdir.makepyfile(
        test_b="""
import pytest
import requests

@pytest.mark.vcr
def test_feature():
    assert requests.get("http://httpbin.org/ip").text == '{"ip": true}'
    """
    )
    # Then cassettes should not collide with each other, they should be separate
    create_file("cassettes/test_a/test_feature.yaml", get_cassette)
    create_file("cassettes/test_b/test_feature.yaml", ip_cassette)
    result = testdir.runpytest()
    result.assert_outcomes(passed=2)


def test_global_mark(testdir, create_file, get_cassette):
    # When only global vcr mark is applied without parameters
    testdir.makepyfile(
        """
import pytest
import requests

pytestmark = [pytest.mark.vcr]


def test_feature():
    assert requests.get("http://httpbin.org/get").text == '{"get": true}'
    """
    )
    # Then tests without own marks should use test function names for cassettes
    create_file("cassettes/test_global_mark/test_feature.yaml", get_cassette)
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


@pytest.mark.skipif(
    VCR_VERSION >= (4, 4, 0),
    reason="Newer VCRpy versions do not use the `assert` statement in matchers",
)
def test_assertions_rewrite(testdir, create_file, get_cassette):
    # When a response match is not found
    testdir.makepyfile(
        """
import pytest
import requests

pytestmark = [pytest.mark.vcr]

def test_feature():
    assert requests.post("http://httpbin.org/get?a=1").text == "{'get': true}"
    """
    )
    create_file("cassettes/test_assertions_rewrite/test_feature.yaml", get_cassette)
    result = testdir.runpytest()
    result.assert_outcomes(failed=1)
    # Then assertions should be rewritten
    result.stdout.fnmatch_lines(["*assert 'POST' == 'GET'", "*Left contains one more item: ('a', '1')"])


def test_default_cassette_always_exist(testdir, create_file, ip_cassette, get_response_cassette):
    # When any test with VCR mark is performed
    testdir.makepyfile(
        f"""
import pytest
import requests


@pytest.mark.vcr(r"{get_response_cassette}")
def test_feature():
    assert requests.get("http://httpbin.org/get").text == '{{"get": true}}'
    assert requests.get("http://httpbin.org/ip").text == '{{"ip": true}}'
    """
    )
    # Then the default cassette should always be used together with the extra one
    create_file("cassettes/test_default_cassette_always_exist/test_feature.yaml", ip_cassette)
    result = testdir.runpytest()
    result.assert_outcomes(passed=1)


def test_relative_cassette_path(testdir, create_file, ip_cassette, get_cassette):
    # When a relative path is used in `pytest.mark.vcr`
    testdir.makepyfile(
        """
import pytest
import requests


@pytest.mark.vcr("ip_cassette.yaml")
def test_feature():
    assert requests.get("http://httpbin.org/get").text == '{"get": true}'
    assert requests.get("http://httpbin.org/ip").text == '{"ip": true}'
    """
    )
    create_file("cassettes/test_relative_cassette_path/test_feature.yaml", get_cassette)
    create_file("cassettes/test_relative_cassette_path/ip_cassette.yaml", ip_cassette)
    result = testdir.runpytest()
    # Then it should be properly loaded and used
    result.assert_outcomes(passed=1)


def test_recording_configure_hook(testdir):
    testdir.makeconftest(
        """
def pytest_recording_configure(config, vcr):
    print("HOOK IS CALLED")
        """
    )
    testdir.makepyfile(
        """
import pytest

@pytest.mark.vcr
def test_feature():
    pass
    """
    )
    result = testdir.runpytest("-s")
    assert "test_recording_configure_hook.py HOOK IS CALLED" in result.outlines
