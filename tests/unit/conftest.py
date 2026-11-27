import pytest

from fortranread import ProcessorProfile


@pytest.fixture(scope="session")
def profile():
    return ProcessorProfile.load()
