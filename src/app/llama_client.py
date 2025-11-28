# This is an example wrapper. Replace model path and loading strategy according to the LLaMA runtime you use.
from transformers import AutoTokenizer, AutoModelForCausalLM
from .config import settings


class LlamaClient:
def __init__(self, model_path: str | None = None):
self.model_path = model_path or settings.llama_model_path
if self.model_path is None:
raise RuntimeError("LLAMA model path is not set. Provide LLAMA_MODEL_PATH in .env")
self.tokenizer = AutoTokenizer.from_pretrained(self.model_path)
self.model = AutoModelForCausalLM.from_pretrained(self.model_path)


def generate_cypher(self, user_question: str) -> str:
prompt = f"""
You are an expert in Cypher query generation. Convert the user question into a Cypher query. Return only the Cypher code.


Question: {user_question}


Cypher:
"""
inputs = self.tokenizer(prompt, return_tensors='pt')
out = self.model.generate(**inputs, max_new_tokens=256)
text = self.tokenizer.decode(out[0], skip_special_tokens=True)
# The model may include prompt + cypher; attempt to isolate cypher after the last occurrence of 'Cypher:'
return text.split('Cypher:')[-1].strip()


def generate_answer(self, user_question: str, graph_data) -> str:
prompt = f"""
User question: {user_question}
Graph data: {graph_data}


Please produce a clear, concise plain-text answer.
"""
inputs = self.tokenizer(prompt, return_tensors='pt')
out = self.model.generate(**inputs, max_new_tokens=256)
return self.tokenizer.decode(out[0], skip_special_tokens=True)