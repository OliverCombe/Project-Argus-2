import config
from security.transport import validate_api_url

API_BASE = validate_api_url(config.API_URL)
STORE = config.load_credentials()
