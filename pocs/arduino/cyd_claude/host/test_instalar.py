import json
import os
import tempfile
import unittest

import instalar

OUTROS = {
    "env": {"CHAVE": "valor-privado"},
    "hooks": {
        "PreToolUse": [{"matcher": "Bash|Read", "hooks": [{"type": "command", "command": "rtk hook claude"}]}],
        "Stop": [{"hooks": [{"type": "command", "command": "say pronto"}]}],
        "Vazio": [],
    },
    "tema": "ação",
}


class Teste(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = os.path.join(tmp.name, "claude", "settings.json")
        self.pasta = os.path.join(tmp.name, "cyd-claude")
        os.makedirs(os.path.dirname(self.config))

    def gravar(self, conteudo):
        with open(self.config, "w", encoding="utf-8") as f:
            f.write(conteudo if isinstance(conteudo, str) else json.dumps(conteudo))
        os.chmod(self.config, 0o600)

    def ler(self):
        with open(self.config, encoding="utf-8") as f:
            return json.load(f)

    def executar(self, acao):
        return instalar.executar(acao, self.config, self.pasta)

    def test_instalar_duas_vezes_nao_duplica(self):
        self.gravar(OUTROS)
        self.executar("instalar")
        primeira = self.ler()
        self.assertEqual(self.executar("instalar"), "Nada a mudar.")
        self.assertEqual(self.ler(), primeira)
        for evento in instalar.EVENTOS:
            nossos = [h for g in primeira["hooks"][evento] for h in g["hooks"] if instalar.MARCA in h["command"]]
            self.assertEqual(len(nossos), 1, evento)
        self.assertTrue(os.path.exists(os.path.join(self.pasta, "gancho.py")))
        self.assertEqual(os.stat(self.config).st_mode & 0o777, 0o600)

    def test_instalar_preserva_e_remover_restaura(self):
        self.gravar(OUTROS)
        self.executar("instalar")
        self.assertEqual(self.ler()["hooks"]["Stop"][0], OUTROS["hooks"]["Stop"][0])
        self.assertEqual(self.ler()["env"], OUTROS["env"])
        self.executar("remover")
        self.assertEqual(self.ler(), OUTROS)
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "gancho.py")))

    def test_remove_so_o_nosso_em_grupo_misto(self):
        self.gravar({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "outro"},
            {"type": "command", "command": "python3 /a/cyd-claude/gancho.py"}]}]}})
        self.executar("remover")
        self.assertEqual(self.ler(), {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "outro"}]}]}})

    def test_config_invalida_nao_e_alterada(self):
        for ruim in ("{invalido", "[]", '{"hooks": []}', '{"hooks": {"Stop": {}}}', '{"hooks": {"Stop": [{}]}}'):
            self.gravar(ruim)
            with self.assertRaises(instalar.ConfigInvalida):
                self.executar("instalar")
            with open(self.config) as f:
                self.assertEqual(f.read(), ruim)

    def test_dry_run_nao_altera_nem_mostra_o_resto(self):
        self.gravar(OUTROS)
        saida = self.executar("dry-run")
        self.assertIn("gancho.py", saida)
        self.assertNotIn("valor-privado", saida)
        self.assertEqual(self.ler(), OUTROS)
        self.assertFalse(os.path.exists(self.pasta))

    def test_backup_e_arquivo_inexistente(self):
        self.executar("instalar")
        self.assertIn("Stop", self.ler()["hooks"])
        self.executar("remover")
        self.assertEqual(self.ler(), {})
        backups = [n for n in os.listdir(self.pasta) if n.startswith("settings-")]
        self.assertEqual(len(backups), 1)

    def test_preserva_link_simbolico(self):
        self.gravar(OUTROS)
        real = self.config + ".real"
        os.rename(self.config, real)
        os.symlink(real, self.config)
        self.executar("instalar")
        self.assertTrue(os.path.islink(self.config))


if __name__ == "__main__":
    unittest.main()
