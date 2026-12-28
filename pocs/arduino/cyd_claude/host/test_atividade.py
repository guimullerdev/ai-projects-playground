import unittest

from atividade import ESQUECER, Atividade


class TesteAtividade(unittest.TestCase):
    def setUp(self):
        self.a = Atividade()

    def ev(self, tipo, sessao="s", agora=0.0, **k):
        self.a.evento(dict(k, evento=tipo, sessao=sessao), agora)
        return self.a.total(agora)

    def test_turno_comeca_e_termina(self):
        for fim in ("Stop", "StopFailure", "Interrupt", "SessionEnd"):
            self.assertEqual(self.ev("UserPromptSubmit"), 1)
            self.assertEqual(self.ev("PostToolUse"), 1)
            self.assertEqual(self.ev("UserPromptSubmit", "outra"), 2)
            self.assertEqual(self.ev(fim, "outra"), 1)
            self.assertEqual(self.ev(fim), 0)

    def test_subagentes_em_segundo_plano_continuam(self):
        self.ev("UserPromptSubmit")
        self.assertEqual(self.ev("Stop", pausada=True), 1)
        self.assertEqual(self.ev("Stop", pausada=False), 0)

    def test_daemon_ligado_no_meio_do_turno(self):
        self.assertEqual(self.ev("PostToolUse"), 1)

    def test_outros_avisos_nao_contam(self):
        self.assertEqual(self.ev("Notification"), 0)

    def test_parada_a_espera_do_usuario_nao_conta(self):
        self.ev("PermissionRequest")
        self.assertEqual((self.a.total(0, ["s"]), self.a.total(0)), (0, 1))

    def test_sessao_sem_sinal_e_esquecida(self):
        self.ev("UserPromptSubmit")
        self.assertEqual((self.a.total(ESQUECER - 1), self.a.total(ESQUECER)), (1, 0))


if __name__ == "__main__":
    unittest.main()
