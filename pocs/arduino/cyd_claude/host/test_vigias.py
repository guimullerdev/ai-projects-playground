import subprocess
import unittest
from unittest import mock

import vigias
from vigias import Vigias, interpretar_pmset

PMSET = ("Now drawing from '%s'\n"
         " -InternalBattery-0 (id=123)\t%d%%; %s; 1:02 remaining present: true\n")


def lei(bateria=80, tomada=False, disco=50, carga=1.0, nucleos=8):
    return dict(bateria=bateria, tomada=tomada, disco=disco, carga=carga, nucleos=nucleos)


class TesteLeitura(unittest.TestCase):
    def test_na_bateria_nao_confunde_discharging(self):
        texto = PMSET % ("Battery Power", 18, "discharging")
        self.assertEqual(interpretar_pmset(texto), (18, False))

    def test_na_tomada(self):
        for estado in ("charging", "charged", "AC attached; not charging"):
            texto = PMSET % ("AC Power", 100, estado)
            self.assertEqual(interpretar_pmset(texto), (100, True))

    def test_mac_sem_bateria_e_texto_vazio(self):
        self.assertEqual(interpretar_pmset("Now drawing from 'AC Power'\n"), (None, True))
        self.assertEqual(interpretar_pmset(""), (None, False))

    def test_ler_devolve_todas_as_chaves(self):
        self.assertEqual(set(vigias.ler()), {"bateria", "tomada", "disco", "carga", "nucleos"})

    def test_pmset_que_falha_nao_derruba_o_resto(self):
        uso = mock.Mock(total=200, free=50)
        erro = subprocess.TimeoutExpired("pmset", 5)
        with mock.patch("subprocess.run", side_effect=erro) as run, \
                mock.patch("shutil.disk_usage", return_value=uso), \
                mock.patch("os.getloadavg", return_value=(1.0, 2.5, 3.0)), \
                mock.patch("os.cpu_count", return_value=8):
            leitura = vigias.ler()
        self.assertEqual(run.call_args[1]["timeout"], 5)
        self.assertEqual(leitura, lei(None, False, 75, 2.5, 8))

    def test_disco_e_carga_que_falham(self):
        saida = mock.Mock(stdout=PMSET % ("AC Power", 90, "charging"))
        with mock.patch("subprocess.run", return_value=saida), \
                mock.patch("shutil.disk_usage", side_effect=OSError), \
                mock.patch("os.getloadavg", side_effect=OSError), \
                mock.patch("os.cpu_count", return_value=8):
            leitura = vigias.ler()
        self.assertEqual(leitura, lei(90, True, None, None, 8))


class TesteVigias(unittest.TestCase):
    def setUp(self):
        self.agora = 1000.0
        self.v = Vigias(relogio=lambda: self.agora)

    def titulo(self):
        return self.v.mensagem().get("titulo")

    def fechar(self):
        return self.v.dispensar(self.v.mensagem()["n"])

    def test_sem_aviso(self):
        self.assertFalse(self.v.atualizar(lei()))
        self.assertEqual(self.v.mensagem(), {"n": 0})

    def test_bateria_em_20(self):
        self.assertFalse(self.v.atualizar(lei(21)))
        self.assertTrue(self.v.atualizar(lei(20)))
        self.assertEqual(self.v.mensagem(), {
            "n": 1, "titulo": "Bateria fraca", "texto": "20%, fora da tomada",
            "nivel": "atencao", "app": "mac"})
        self.assertFalse(self.v.atualizar(lei(19)))

    def test_bateria_na_tomada_nao_avisa(self):
        self.assertFalse(self.v.atualizar(lei(5, tomada=True)))

    def test_10_substitui_o_de_20_pendente(self):
        self.v.atualizar(lei(18))
        self.assertTrue(self.v.atualizar(lei(10)))
        m = self.v.mensagem()
        self.assertEqual((m["n"], m["titulo"], m["nivel"]), (2, "Bateria no fim", "erro"))
        self.fechar()
        self.assertEqual(self.v.mensagem(), {"n": 0})

    def test_primeira_leitura_no_fim_gera_so_um(self):
        self.v.atualizar(lei(7))
        self.assertEqual(self.titulo(), "Bateria no fim")
        self.fechar()
        self.assertFalse(self.v.atualizar(lei(6)))
        self.assertFalse(self.v.atualizar(lei(15)))
        self.assertEqual(self.v.mensagem(), {"n": 0})

    def test_10_depois_de_dispensar_o_de_20(self):
        self.v.atualizar(lei(20))
        self.fechar()
        self.assertTrue(self.v.atualizar(lei(10)))
        self.assertEqual(self.titulo(), "Bateria no fim")

    def test_bateria_rearma_acima_de_25_ou_na_tomada(self):
        for melhora in (lei(26), lei(15, tomada=True)):
            self.v.atualizar(lei(15))
            self.fechar()
            self.assertFalse(self.v.atualizar(lei(25)))
            self.assertFalse(self.v.atualizar(lei(19)))
            self.v.atualizar(melhora)
            self.assertTrue(self.v.atualizar(lei(19)))
            self.v.atualizar(melhora)

    def test_disco(self):
        self.assertFalse(self.v.atualizar(lei(disco=89)))
        self.assertTrue(self.v.atualizar(lei(disco=92)))
        m = self.v.mensagem()
        self.assertEqual((m["titulo"], m["texto"], m["nivel"]),
                         ("Disco quase cheio", "92% em uso", "atencao"))
        self.fechar()
        self.assertFalse(self.v.atualizar(lei(disco=88)))
        self.assertFalse(self.v.atualizar(lei(disco=95)))
        self.v.atualizar(lei(disco=87))
        self.assertTrue(self.v.atualizar(lei(disco=90)))

    def test_melhora_tira_o_aviso_da_tela_e_da_fila(self):
        self.v.atualizar(lei(15, disco=91, carga=9))
        self.assertFalse(self.v.atualizar(lei(15, disco=50, carga=9)))  # sai da fila
        self.assertEqual(self.titulo(), "Bateria fraca")
        self.assertTrue(self.v.atualizar(lei(15, tomada=True, carga=9)))
        self.assertEqual(self.titulo(), "Processador no limite")
        self.assertTrue(self.v.atualizar(lei(carga=5)))
        self.assertEqual(self.v.mensagem(), {"n": 0})

    def test_processador(self):
        self.assertFalse(self.v.atualizar(lei(carga=7.9)))
        self.assertTrue(self.v.atualizar(lei(carga=9.1)))
        m = self.v.mensagem()
        self.assertEqual((m["titulo"], m["texto"], m["nivel"]),
                         ("Processador no limite", "Carga 9.1 em 8 nucleos", "atencao"))
        self.assertFalse(self.v.atualizar(lei(carga=5.6)))  # 70% ainda nao melhorou
        self.assertEqual(self.titulo(), "Processador no limite")

    def test_processador_espera_melhorar_e_30_minutos(self):
        self.v.atualizar(lei(carga=8))
        self.fechar()
        self.agora += 3600
        self.assertFalse(self.v.atualizar(lei(carga=9)))  # nao melhorou
        self.v.atualizar(lei(carga=2))
        self.assertTrue(self.v.atualizar(lei(carga=9)))
        self.fechar()
        self.agora += 60
        self.v.atualizar(lei(carga=2))
        self.agora += 29 * 60 - 1
        self.assertFalse(self.v.atualizar(lei(carga=9)))  # melhorou, mas e cedo
        self.agora += 1
        self.assertTrue(self.v.atualizar(lei(carga=9)))

    def test_fila_em_ordem_um_por_vez(self):
        self.v.atualizar(lei(disco=95))
        self.assertFalse(self.v.atualizar(lei(15, disco=95)))  # a atual nao mudou
        self.assertEqual(self.titulo(), "Disco quase cheio")
        self.assertTrue(self.fechar())
        self.assertEqual(self.titulo(), "Bateria fraca")
        self.assertEqual(self.v.mensagem()["n"], 2)

    def test_n_antigo_ou_fora_da_vez_e_ignorado(self):
        self.v.atualizar(lei(disco=95))
        self.v.atualizar(lei(15, disco=95))
        self.assertFalse(self.v.dispensar(2))
        self.assertTrue(self.v.dispensar(1))
        self.assertFalse(self.v.dispensar(1))
        self.assertFalse(self.v.dispensar(0))
        self.assertEqual(self.v.mensagem()["n"], 2)

    def test_leitura_que_falha_mantem_o_estado(self):
        cheio = lei(15, disco=95, carga=9)
        self.v.atualizar(cheio)
        nada = lei(None, disco=None, carga=None, nucleos=None)
        self.assertFalse(self.v.atualizar(nada))
        for _ in range(3):
            self.assertTrue(self.fechar())
        self.agora += 3600
        self.assertFalse(self.v.atualizar(nada))
        self.assertFalse(self.v.atualizar(cheio))

    def test_textos_cabem_na_tela(self):
        for carga, nucleos in ((12.3, 10), (99.9, 99), (150.0, 10), (1234.0, 99)):
            v = Vigias()
            v.atualizar(lei(10, disco=100, carga=carga, nucleos=nucleos))
            while v.mensagem()["n"]:
                m = v.mensagem()
                self.assertLessEqual(len(m["titulo"]), 21)
                self.assertLessEqual(len(m["texto"]), 22)
                (m["titulo"] + m["texto"]).encode("ascii")
                if m["titulo"] == "Processador no limite":
                    self.assertIn("%d nucleos" % nucleos, m["texto"])
                v.dispensar(m["n"])


if __name__ == "__main__":
    unittest.main()
