import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta

import medidor

AGORA = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
HOJE = AGORA.date()


def linha(id_, quando=AGORA, cwd="/x/proj", **uso):
    base = {"input_tokens": 1, "cache_creation_input_tokens": 10,
            "cache_read_input_tokens": 100, "output_tokens": 5}
    base.update(uso)
    return json.dumps({"type": "assistant", "timestamp": quando.isoformat(), "cwd": cwd,
                       "requestId": "r" + id_, "message": {"id": id_, "usage": base}}) + "\n"


class Teste(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.leitor = medidor.Leitor(self.tmp.name)

    def gravar(self, nome, *linhas):
        with open(os.path.join(self.tmp.name, nome), "a") as f:
            f.writelines(linhas)

    def resumo(self):
        return medidor.resumir(self.leitor.registros(HOJE), HOJE)

    def test_conta_cada_resposta_uma_vez(self):
        self.gravar("a.jsonl", linha("1"), linha("1"), linha("2"))
        self.gravar("b.jsonl", linha("1"))
        self.assertEqual(self.resumo()["hoje"],
                         {"entrada": 22, "saida": 10, "cache": 200, "respostas": 2})

    def test_separa_dias_e_ignora_antigos(self):
        self.gravar("a.jsonl", linha("1"), linha("2", AGORA - timedelta(days=1)),
                    linha("3", AGORA - timedelta(days=7)))
        r = self.resumo()
        self.assertEqual(r["hoje"]["respostas"], 1)
        self.assertEqual(r["semana"]["respostas"], 2)
        self.assertEqual([t for _, t in r["dias"]], [0, 0, 0, 0, 0, 16, 16])

    def test_rele_arquivo_que_cresceu(self):
        self.gravar("a.jsonl", linha("1"))
        self.resumo()
        self.gravar("a.jsonl", linha("2"))
        self.assertEqual(self.resumo()["hoje"]["respostas"], 2)

    def test_ignora_linhas_invalidas(self):
        self.gravar("a.jsonl", '{"usage" cortada\n', '{"type":"user","x":"usage"}\n', linha("1"))
        self.assertEqual(self.resumo()["hoje"]["respostas"], 1)

    def test_nome_do_projeto(self):
        repo = os.path.join(self.tmp.name, "meu-repo")
        os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(os.path.join(repo, "sub"))
        self.assertEqual(medidor.nome_projeto(repo + "/sub"), "meu-repo")
        self.assertEqual(medidor.nome_projeto(repo + "/.claude/worktrees/abc"), "meu-repo")

    def test_vazio(self):
        self.assertEqual(self.resumo()["projetos"], [])


if __name__ == "__main__":
    unittest.main()
