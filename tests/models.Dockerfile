# The app's image plus the test runner, for `scripts/test_models.py`. Never deployed.
FROM jarvis-modeltest-app
USER root
RUN pip install --no-cache-dir pytest==9.2.0 pytest-asyncio==1.5.0 pytest-xdist==3.9.0 httpx2==2.18.2
USER jarvis
