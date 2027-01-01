import unittest
from unittest.mock import patch
from comparar_motores import inferir,prompt,rate,MODELO
class TestComparador(unittest.TestCase):
    def test_prompt_identico(self):
        llamadas=[]
        def fake(url,payload,sse=False):
            llamadas.append((url,payload,sse))
            if sse:return {"stop":True,"timings":{"prompt_ms":10,"prompt_n":3,"cache_n":5,"predicted_ms":100,"predicted_n":2}},"hola",11,111
            return {"done":True,"prompt_eval_duration":10000000,"prompt_eval_count":3,"eval_duration":100000000,"eval_count":2},"hola",11,111
        with patch("comparar_motores.stream",fake):
            a=inferir("ollama","http://local","pregunta",2);b=inferir("llama","http://local","pregunta",2)
        self.assertEqual(llamadas[0][1]["prompt"],llamadas[1][1]["prompt"])
        self.assertTrue(llamadas[0][1]["raw"])
        self.assertEqual(a["tokens_s"],b["tokens_s"]);self.assertEqual(b["cache_tokens"],5)
    def test_prompt_chatml(self):
        self.assertTrue(prompt("hola").endswith("<|im_start|>assistant\n"))
    def test_sin_inventar_tasa(self):
        self.assertIsNone(rate(1,None));self.assertIsNone(rate(1,0))
if __name__=="__main__":unittest.main()
