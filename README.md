# Runtime TV M3U — SS IPTV

Projeto dedicado à coleta de canais lineares gratuitos disponibilizados pela Runtime TV (infraestrutura OTTera) e geração de playlist M3U para SS IPTV.

## Recursos

- Consulta o endpoint público de catálogo linear da Runtime/OTTera (`object_type=video`, `video_type=linear`).
- Solicita catálogo em português (`language=pt`) e território Brasil (`force_country_code=BR`).
- Coleta até 500 resultados por consulta.
- Usa o nome oficial, logo e primeira categoria informada pela fonte.
- Mantém `group-title` com a categoria do catálogo, sem agrupar tudo em uma categoria genérica.
- Deduplica por ID e URL.
- Preserva o catálogo anterior em caso de erro HTTP, JSON inválido ou coleta vazia.
- Mantém canais ausentes por 5 ciclos e remove somente quando completam 6 atualizações consecutivas sem reaparecer.
- Gera playlist UTF-8, sem comentários entre `#EXTM3U` e o primeiro canal.
- Atualização automática pelo GitHub Actions a cada 6 horas, além de execução manual.

## Arquivos

```text
.
├── gerar_m3u.py
├── requirements.txt
├── README.md
├── data/
│   └── catalogo.json       # estado incremental e contador de ausências
├── playlists/
│   └── runtime-tv.m3u      # playlist para SS IPTV
├── tests/
│   └── test_incremental.py
└── .github/
    └── workflows/
        └── atualizar.yml
```

## Instalação no GitHub

1. Crie um repositório público no GitHub, por exemplo `runtime-tv-ssiptv`.
2. Extraia o ZIP e envie **todo o conteúdo** para a raiz do repositório.
3. Abra **Settings → Actions → General → Workflow permissions**.
4. Marque **Read and write permissions** e salve.
5. Abra **Actions → Atualizar lista Runtime TV M3U → Run workflow**.
6. Ao terminar, confira `playlists/runtime-tv.m3u` e `data/catalogo.json`.

O workflow usa permissões de escrita para salvar a lista e o estado incremental no próprio repositório.

## Link para o SS IPTV

Depois de publicar o repositório, use este endereço RAW (substitua `USUARIO` pelo seu usuário do GitHub):

```text
https://raw.githubusercontent.com/USUARIO/runtime-tv-ssiptv/main/playlists/runtime-tv.m3u
```

No SS IPTV: Configurações → Playlists / Listas de reprodução → Adicionar → cole o endereço RAW → Salvar.

## Atualização a cada 6 horas

O agendamento UTC `0 */6 * * *` executa às 00:00, 06:00, 12:00 e 18:00 UTC. O horário pode variar alguns minutos conforme a fila do GitHub Actions. Também é possível executar manualmente pela aba Actions.

## Regra de preservação

O arquivo `data/catalogo.json` guarda o último catálogo válido e o contador de ausências de cada canal:

- Canal encontrado novamente: metadados atualizados e contador zerado.
- Canal não encontrado: contador aumenta em 1.
- Ausência de 1 a 5 execuções: canal continua na M3U.
- Ausência na 6ª execução consecutiva: canal é removido.
- Falha de comunicação, resposta inválida ou catálogo vazio: execução aborta sem alterar lista nem contadores.

A contagem é feita por execução bem-sucedida do catálogo, não por tempo. Como o workflow executa de seis em seis horas, seis ausências correspondem normalmente a cerca de 36 horas.

## Execução local

Requer Python 3.10 ou superior.

```bash
pip install -r requirements.txt
python gerar_m3u.py
```

## Testes locais sem acesso à Runtime

```bash
python -m unittest discover -s tests -v
```

## Observações importantes

- A coleta usa o catálogo linear disponibilizado pela Runtime/OTTera, não o catálogo VOD de filmes e séries sob demanda.
- Os endereços de reprodução são fornecidos pela própria plataforma. Alguns canais podem usar URLs assinadas, tokens, anúncios ou restrições regionais e podem mudar sem aviso.
- O projeto mantém a URL HLS retornada pela fonte sem remover parâmetros funcionais. Isso evita quebrar streams que dependem desses parâmetros.
- O workflow protege a playlist contra falhas de coleta, mas não consegue garantir disponibilidade permanente de cada transmissão.
- O catálogo retornado pela API pode variar conforme país, idioma e disponibilidade do serviço.

## Licença

MIT — o projeto não hospeda nem retransmite conteúdo; organiza metadados e endereços públicos fornecidos pelo serviço de origem.
