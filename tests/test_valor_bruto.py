"""Regressões do relatório consolidado: vServ, migração e notas canceladas."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reportlab import rl_config
from tsart_extractor.core import settings as config
from tsart_extractor.persistence import repository as storage
from tsart_extractor.services.api.parser import parse_nfse_xml
from tsart_extractor.services.reporting import gerar_relatorio


def xml_nfse(chave, bruto="1000.00", liquido="950.00", namespace=True):
    ns = ' xmlns="http://www.sped.fazenda.gov.br/nfse"' if namespace else ''
    serv = '' if bruto is None else f'<vServ>{bruto}</vServ>'
    return (
        f'<NFSe{ns}><infNFSe Id="NFS{chave}"><nNFSe>123</nNFSe>'
        '<emit><CNPJ>12345678000199</CNPJ><xNome>Empresa</xNome></emit>'
        f'<valores><vLiq>{liquido}</vLiq></valores>'
        '<DPS><infDPS><dhEmi>2026-12-01T12:00:00-03:00</dhEmi>'
        '<toma><CNPJ>11111111000111</CNPJ><xNome>Cliente</xNome></toma>'
        f'<valores><vServPrest>{serv}</vServPrest></valores>'
        '</infDPS></DPS></infNFSe></NFSe>'
    ).encode('utf-8')


class ValorBrutoTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.pasta = Path(temp.name)
        self.db = self.pasta / 'notas.db'
        for objeto, nome, valor in (
            (storage, 'DB_PATH', self.db),
            (config, 'XML_DIR', self.pasta / 'xml'),
            (rl_config, 'pageCompression', 0),
        ):
            p = patch.object(objeto, nome, valor)
            p.start()
            self.addCleanup(p.stop)

    def test_extrai_bruto_e_liquido_com_e_sem_namespace(self):
        for ns in (True, False):
            with self.subTest(namespace=ns):
                info = parse_nfse_xml(xml_nfse('1' * 50, namespace=ns))
                self.assertEqual(info['valor_bruto'], 1000.00)
                self.assertEqual(info['valor_liquido'], 950.00)

    def test_zero_valido_e_sem_fallback_para_liquido(self):
        self.assertEqual(parse_nfse_xml(xml_nfse('1' * 50, '0.00'))['valor_bruto'], 0.0)
        for bruto in (None, '', 'NaN', 'Inf', '-1.00', 'invalido'):
            with self.subTest(bruto=bruto):
                self.assertIsNone(parse_nfse_xml(xml_nfse('1' * 50, bruto))['valor_bruto'])

    def test_ignora_vserv_fora_da_dps_principal(self):
        xml = xml_nfse('1' * 50, None).replace(
            b'<DPS>', b'<outraSecao><vServ>9999.00</vServ></outraSecao><DPS>', 1
        )
        self.assertIsNone(parse_nfse_xml(xml)['valor_bruto'])

    def test_migracao_e_recuperacao_preservam_nsu_e_cancelamento(self):
        chave = '2' * 50
        xml = self.pasta / 'antigo.xml'
        xml.write_bytes(xml_nfse(chave, '1234.56', '1000.00'))
        with sqlite3.connect(self.db) as conn:
            conn.execute('''CREATE TABLE notas (
                chave TEXT PRIMARY KEY, nsu INTEGER, tipo_documento TEXT,
                cnpj_prestador TEXT, tomador_documento TEXT, tomador_nome TEXT,
                data_emissao TEXT, situacao TEXT, valor_liquido REAL,
                xml_local_path TEXT, pdf_local_path TEXT)''')
            conn.execute('INSERT INTO notas VALUES (?,?,?,?,?,?,?,?,?,?,?)', (
                chave, 27, 'NFSE', '12345678000199', '11111111000111', 'Cliente',
                '2026-12-01', 'Cancelada', 1000.0, str(xml), 'danfse.pdf',
            ))
        storage.init_db()
        storage.set_last_nsu(28, '12345678000199')
        storage.init_db()  # migração idempotente
        nota = storage.buscar_nota(chave)
        self.assertIsNone(nota.valor_bruto)
        saida = self.pasta / 'relatorio.pdf'
        gerar_relatorio([nota], 'Empresa', '12345678000199', saida)
        atual = storage.buscar_nota(chave)
        self.assertEqual(atual.valor_bruto, 1234.56)
        self.assertEqual(atual.valor_liquido, 1000.0)
        self.assertEqual(atual.situacao, 'Cancelada')
        self.assertEqual(atual.nsu, 27)
        self.assertEqual(atual.pdf_local_path, 'danfse.pdf')
        self.assertEqual(atual.xml_local_path, str(xml))
        self.assertEqual(storage.get_last_nsu('12345678000199'), 28)
        pdf = saida.read_bytes()
        self.assertIn(b'1.234,56', pdf)
        self.assertIn(b'Total Bruto \\(Emitidas\\): R$ 0,00', pdf)

    def test_relatorio_soma_apenas_emitidas_e_usa_cache(self):
        storage.init_db()
        notas = [
            storage.Nota('1' * 50, valor_bruto=1000.25, valor_liquido=950.0),
            storage.Nota('2' * 50, valor_bruto=2000.75, valor_liquido=1900.0),
            storage.Nota('3' * 50, valor_bruto=700.0, valor_liquido=650.0, situacao='Cancelada'),
        ]
        with patch('tsart_extractor.services.reporting.obter_xml', side_effect=AssertionError('cache deveria ser usado')):
            saida = gerar_relatorio(notas, 'Empresa', '12345678000199', self.pasta / 'total.pdf')
        pdf = saida.read_bytes()
        self.assertIn(b'Valor Bruto', pdf)
        for valor in (b'1.000,25', b'2.000,75', b'700,00'):
            self.assertIn(valor, pdf)
        self.assertIn(b'Total Bruto \\(Emitidas\\): R$ 3.001,00', pdf)
        self.assertNotIn(b'950,00', pdf)

    def test_xml_ausente_ou_de_outra_nota_bloqueia_relatorio(self):
        storage.init_db()
        chave = '4' * 50
        nota = storage.Nota(chave, valor_liquido=950.0)
        saida = self.pasta / 'erro.pdf'
        with self.assertRaisesRegex(ValueError, chave):
            gerar_relatorio([nota], 'Empresa', '12345678000199', saida)
        self.assertFalse(saida.exists())
        xml = self.pasta / 'errado.xml'
        xml.write_bytes(xml_nfse('9' * 50))
        nota.xml_local_path = str(xml)
        with self.assertRaisesRegex(ValueError, 'XML não corresponde'):
            gerar_relatorio([nota], 'Empresa', '12345678000199', saida)
        self.assertFalse(saida.exists())

    def test_upsert_nao_apaga_valor_bruto_conhecido(self):
        storage.init_db()
        chave = '5' * 50
        storage.upsert_nota(storage.Nota(chave, valor_bruto=123.45))
        storage.upsert_nota(storage.Nota(chave, valor_bruto=None))
        self.assertEqual(storage.buscar_nota(chave).valor_bruto, 123.45)
        storage.upsert_nota(storage.Nota(chave, valor_bruto=0.0))
        self.assertEqual(storage.buscar_nota(chave).valor_bruto, 0.0)


if __name__ == '__main__':
    unittest.main()
