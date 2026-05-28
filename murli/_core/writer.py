from enum import Enum


class OutputFormat(Enum):
    TEXT = "text"


class Writer:
    def __init__(self, stdout=None, stderr=None, output_format=None, agent_mode=False):
        self.stdout = stdout
        self.stderr = stderr
        self.output_format = output_format
        self.agent_mode = agent_mode
