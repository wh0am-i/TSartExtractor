# TSartExtractor — correção do valor bruto

Correção baseada na branch `main` do repositório `wh0am-i/TSartExtractor`, com os quatro arquivos originais conferidos por SHA Git.

## Instalação

1. Feche o TSartExtractor. Faça uma cópia de segurança de `%USERPROFILE%\.nfse_downloader\notas.db` e de eventuais alterações locais no código.
2. Extraia o ZIP na raiz do repositório, preservando as pastas `tsart_extractor` e `tests`, e substitua os quatro arquivos Python existentes. Não substitua o banco de dados.
3. Abra o aplicativo normalmente. A coluna `valor_bruto` será criada automaticamente quando `init_db()` for executada.
4. Selecione o período desejado e gere o relatório consolidado novamente. Os valores antigos ainda não armazenados serão recuperados dos XMLs locais e persistidos sob demanda.

Alternativamente, aplique apenas o patch na raiz do repositório (não use as duas formas de instalação):

```sh
git apply --check correcao.patch
git apply correcao.patch
```

Para rodar os testes, copie também `tests/test_valor_bruto.py` para a pasta de testes do repositório e execute:

```sh
python -m unittest discover -s tests -p test_valor_bruto.py -v
```

## Comportamento

- Valor bruto: `infNFSe/DPS/infDPS/valores/vServPrest/vServ`, antes de retenções e descontos.
- O líquido continua armazenado e usado na interface como antes. O DANFSe individual não foi alterado.
- As notas canceladas são exibidas no relatório, mas não entram no total.
- O banco existente é migrado sem apagar notas, caminhos, NSUs ou situações.
- A recuperação de valores antigos é local e ocorre na primeira geração do relatório para cada nota, sem chamadas adicionais à API. Se faltar o XML ou o valor não puder ser identificado, o relatório é interrompido com uma mensagem indicando a chave. Sincronize os XMLs e tente novamente. Nenhum valor líquido é utilizado como substituto do bruto.
- O total usa `Decimal` para evitar acúmulo de erros de soma de ponto flutuante.

## Validação

Os quatro arquivos originais tinham os mesmos hashes de blob do GitHub; `git apply --check` e a compilação dos quatro módulos foram bem-sucedidos. Sete testes de regressão passaram em ambiente isolado com XMLs sintéticos, SQLite temporário, ReportLab e dependências de configuração auxiliares isoladas. Não foi executada a aplicação gráfica completa, a suíte inteira ou a API de produção com certificado A1.
