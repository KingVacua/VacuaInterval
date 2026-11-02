import os
import pytest
from .core import Config, Engine

@pytest.fixture(scope='session')
def hygiene_engine():
    engine=Engine(Config.environment())
    try:
        yield engine
    finally:
        engine.verify_session()

@pytest.fixture
def hygiene_db(hygiene_engine):
    run=os.environ.get('GITHUB_RUN_ID','local')
    attempt=os.environ.get('GITHUB_RUN_ATTEMPT','1')
    with hygiene_engine.sandbox(f'{run}:{attempt}') as box:
        yield box
