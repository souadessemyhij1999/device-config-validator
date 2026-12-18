"""devcheck: validate home-appliance configuration files."""
from .issues import Issue, Report, Severity
from .validator import Validator

__version__ = "0.1.0"
__all__ = ["Issue", "Report", "Severity", "Validator", "__version__"]
