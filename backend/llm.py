import os

from functools import lru_cache
from langchain.chat_models import init_chat_model

from backend.config import load_env


load_env()


@lru_cache(maxsize=1)
def get_llm():

    return init_chat_model(
        os.getenv("LLM_MODEL", "openai:gpt-6-luna")
    )