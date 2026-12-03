## Correção de reprodução — versão revisada

A falha relatada no VLC/SS IPTV não foi reproduzida neste ambiente. Portanto, não se pode afirmar que o intermediário de anúncios foi a causa comprovada.

Nesta revisão, o gerador prefere o feed HLS direto da OTTera **apenas após confirmar a reprodução pela URL**, com decodificação de vídeo e áudio. O feed é derivado dos segmentos públicos do canal e verificado; não é publicado apenas por ter sido inferido. Quando o feed direto não passa, o endereço original só é aceito após o mesmo teste de reprodução.

Resultado desta revisão: 22 transmissões encontradas, 20 com vídeo e áudio confirmados e 2 inconclusivas. São 23 entradas por categoria para 20 URLs distintas. Foram confirmados 17 feeds diretos OTTera; três canais usam outras entradas verificadas. Os testes foram realizados com FFmpeg usando a identificação HTTP do VLC, **não com o aplicativo VLC nem com uma TV SS IPTV**. A conexão residencial brasileira permanece não verificada.

Substitua a lista antiga por `lista_confirmada.m3u` e recarregue a playlist no aplicativo. Se continuar sem tocar, teste um canal no VLC e envie o nome do canal e as mensagens de erro (Ferramentas → Mensagens, nível 2), além do `relatorio.json` gerado pelo `rodar_no_brasil.bat`. Não publique URLs de sessão ou dados pessoais nos logs.

As atualizações a cada 6 horas, categorias, logos, estado anterior e regra de seis falhas consecutivas foram mantidos. Falhas de rede/região continuam inconclusivas e não aumentam o contador.

# Runtime ao vivo — M3U para SS IPTV

Projeto para coletar os **canais ao vivo disponíveis no catálogo brasileiro da Runtime**, verificar vídeo e atualizar a playlist no GitHub a cada seis horas. Python 3.10+ sem pacotes pip; FFmpeg para confirmar a decodificação de vídeo.

> Este projeto é de canais ao vivo, não do catálogo de filmes e episódios sob demanda. O catálogo BR também inclui canais globais em inglês e espanhol: eles não foram filtrados, pois a solicitação é buscar todos os canais disponíveis.

## Resultado da entrega

- 22 transmissões identificadas no catálogo BR.
- 20 transmissões com manifesto HLS, segmentos baixados e quadro de vídeo decodificado.
- 2 inconclusivas: **Tratamento de Choque** e **TV ZYN**. O player recusou acesso no ambiente de teste; não foram inventados links nem incluídas entradas sem vídeo confirmado.
- 23 entradas na M3U, correspondentes a 20 transmissões. Moviesphere Brazil, Masterchef Brazil e Canal 6 CDMX aparecem em duas categorias originais; não são canais extras.
- 18 testes automatizados da lógica passaram.
- As 20 URLs distintas extraídas da M3U final também passaram por nova validação real de vídeo.

O ambiente de teste não é uma conexão residencial brasileira. Portanto, **não há garantia de reprodução das mesmas 20 URLs no Brasil ou no seu modelo de TV**. Execute `rodar_no_brasil.bat` para validar a partir da sua conexão. Não foi possível confirmar a reprodução das duas transmissões inconclusivas; o projeto volta a procurá-las em cada execução.

## Arquivos

| Arquivo | Função |
|---|---|
| `gerar_m3u.py` | Descobre todos os canais, resolve HLS, testa e gera listas |
| `lista.m3u` | Lista principal: canais confirmados e canais anteriormente publicados em período de retenção |
| `lista_confirmada.m3u` | Somente canais com vídeo confirmado na última execução |
| `estado_canais.json` | URLs anteriores e contadores persistentes de falhas |
| `catalogo_canais.json` | Todos os canais encontrados, inclusive os sem link confirmado |
| `relatorio.json` | Cobertura da paginação, testes, motivos de falha e alterações |
| `fontes_alternativas.json` | Pontos de entrada públicos de provedores, com referências de origem |
| `rodar_no_brasil.bat` | Execução local no Windows |
| `test_gerar_m3u.py` | Testes de retenção, recuperação, categorias e proteção contra perda |
| `.github/workflows/atualizar.yml` | Atualização e publicação automática |

## Implantar no GitHub

1. Extraia o ZIP.
2. Crie um **repositório público**, por exemplo `runtime-live-m3u`. Público facilita o acesso direto do SS IPTV; não exige tokens na TV.
3. Envie **o conteúdo** da pasta do projeto para a raiz do repositório, não a pasta envolvente. Inclua a pasta oculta `.github`, com o workflow. Se o upload pelo navegador não mostrar essa pasta, crie `.github/workflows/atualizar.yml` pelo botão **Add file → Create new file**, copiando o arquivo do pacote.
4. Em **Settings → Actions → General → Workflow permissions**, habilite **Read and write permissions**.
5. Em **Actions → Atualizar Runtime ao vivo**, escolha **Run workflow**.
6. Confira `relatorio.json`: execução verde não substitui a contagem de canais e os resultados de vídeo.
7. Abra `lista.m3u` no repositório e clique em **Raw**. Copie o endereço dessa página.

O agendamento usa `17 */6 * * *`: 00:17, 06:17, 12:17 e 18:17 UTC; no horário de Brasília, 21:17, 03:17, 09:17 e 15:17. O GitHub pode atrasar tarefas agendadas; não é um serviço com horário exato garantido. O agendamento funciona na branch padrão. Em repositórios públicos sem atividade prolongada, o GitHub pode desativar agendamentos; reative em Actions quando necessário.

Não é necessário habilitar GitHub Pages. O endereço Raw do arquivo é suficiente. Os commits das listas geradas não iniciam uma segunda execução, porque o workflow filtra os arquivos de código/configuração.

## Configurar o SS IPTV

1. Na TV, abra SS IPTV → **Configurações → Conteúdo → Listas externas**.
2. Adicione uma lista com o nome **Runtime** e o endereço **Raw** de `lista.m3u`.
3. Salve e volte à tela principal. Recarregue a lista quando necessário.

A atualização de seis em seis horas é do arquivo no GitHub. O SS IPTV precisa buscar novamente o arquivo; o aplicativo pode manter cache até você recarregar/reabrir a lista.

### Otimizações e categorias

- M3U em UTF-8, sem BOM, preservando acentos.
- `tvg-name`, `tvg-logo`, `group-title` e `#EXTGRP`.
- `#EXTSIZE:medium` para blocos médios quando suportado pelo aplicativo.
- `EXTINF:-1` para canais ao vivo; não usa `content-type="video"`, pois esse atributo é destinado a VOD.
- Teste preferindo H.264 e resolução até 720p quando disponível.
- A lista publica o ponto de entrada do provedor, não o endereço de um segmento ou variante de sessão. **A qualidade de reprodução fica a cargo do HLS/SS IPTV**, e não há garantia de limitar a TV a 720p em todos os canais.
- Categorias vêm de `meta.categories` da Runtime. Exemplos: Ação, Comédia, Crime, Romance, Animação, Thriller, Entertainment e News. Algumas são em inglês no próprio catálogo; não são traduzidas.
- Categorias repetidas dentro de um canal são deduplicadas. Quando há dois gêneros diferentes, o canal aparece nos dois grupos, com um único contador por transmissão.
- Nomes iguais não são usados para unir transmissões: Runtime Brasil e Runtime em inglês, por exemplo, têm identificadores distintos.

Não acompanha EPG XML. `tvg-id` identifica os canais dentro deste projeto e não promete correspondência com um serviço EPG externo.

## Regra das seis atualizações

Para cada transmissão, o arquivo `estado_canais.json` mantém `falhas_consecutivas`:

| Situação | Comportamento |
|---|---|
| Vídeo confirmado | Atualiza URL e zera falhas |
| Canal novo com vídeo confirmado | Adiciona imediatamente |
| Falha comprovada de transmissão | Soma uma falha; preserva até a quinta |
| Sexta falha comprovada | Deixa de publicar o canal; mantém registro para detectar retorno |
| Canal ausente após varredura completa no mesmo país | Soma uma falha |
| HTTP 401/403/451, timeout, rede, servidor indisponível ou recusa de acesso | Inconclusivo: conserva URL e contador |
| Coleta incompleta, formato alterado ou erro geral da API | Não altera lista anterior nem contadores |
| Nenhum vídeo confirmado na execução | Congela contadores por possível indisponibilidade global |

São **seis falhas consecutivas avaliáveis**, não seis tentativas bloqueadas por país. Uma confirmação entre falhas zera o contador. Com execuções regulares de seis em seis horas, o sexto resultado de falha chega cerca de 36 horas depois do último sucesso, mas atrasos, execuções manuais e resultados inconclusivos alteram esse prazo.

Nunca apague `estado_canais.json` para atualizar o código: isso perde o histórico. Não sobrescreva esse arquivo com o estado inicial do pacote ao atualizar uma instalação existente. A ausência de todos os canais ou a impossibilidade de confirmar qualquer vídeo ativa a proteção global, em vez de apagar uma lista inteira.

## Como a coleta funciona

O site carrega o catálogo por JavaScript e usa a API OTTera. O script lê a configuração pública atual da Runtime a cada execução, sem fixar o token público do site no código. Consulta os índices `linear_channel` e `video`/`linear` e percorre a paginação até resposta vazia, com proteção contra repetição. O relatório registra quantidades anunciadas, retornadas e a página final.

Na entrega, o índice `linear_channel` retornou 22 transmissões e a página seguinte ficou vazia. O índice de objetos de vídeo possui também registros sem transmissão associada e pode anunciar uma quantidade maior que a efetivamente retornada. Esses registros são reportados, não convertidos em canais fictícios. A cobertura declarada é do **catálogo BR acessível via API**, não de todos os países do serviço nem de VOD.

Prioridade de reprodução:

1. Link HLS atual do player da Runtime.
2. Quando o player aponta para OTTera SSAI, ponto público do mesmo `network_id`, testado antes de publicar. Essa entrada continua incluindo publicidade.
3. Alternativas públicas registradas em `fontes_alternativas.json`.
4. URL anteriormente publicada, sempre testada novamente.

Os nomes, categorias e seleção do catálogo vêm da Runtime. **Alguns links alternativos foram localizados em agregadores públicos**, mas apontam ao provedor OTTera ou Amagi, não a um servidor de retransmissão deste projeto. Masterchef Brazil usa uma distribuição pública Amagi/Plex do mesmo canal porque o player regional não liberou o link aqui. As referências estão no JSON. Não há garantia de que essas distribuições continuem equivalentes ou disponíveis; revise o relatório se houver alteração de programação.

O script não executa scripts recebidos, não quebra DRM, não coleta credenciais e não falsifica um IP brasileiro. Respeite os termos do provedor; a disponibilidade técnica de um link não concede direitos de redistribuir o conteúdo. O projeto publica referências aos streams, não arquivos de vídeo.

## Rodar no Windows a partir do Brasil

1. Instale Python 3.10 ou superior pelo site oficial python.org.
2. Para validar vídeo, instale FFmpeg portátil. Uma opção é o pacote `ffmpeg-release-essentials.zip` do site gyan.dev. Extraia de modo que exista `C:\ffmpeg\bin\ffmpeg.exe`.
3. Dê dois cliques em `rodar_no_brasil.bat`.
4. Confira o novo `relatorio.json` e a lista gerada.
5. Para publicar os resultados locais, envie `lista.m3u`, `lista_confirmada.m3u`, `estado_canais.json`, `catalogo_canais.json` e `relatorio.json` para o mesmo repositório.

O BAT usa `py -3` e depois tenta `python`, evitando o alias falso da Microsoft Store. O PATH do FFmpeg só é modificado dentro dessa janela: não altera o PATH global nem outros aplicativos.

GitHub Actions normalmente roda fora do Brasil. A seleção do catálogo BR não muda o IP de saída nem elimina bloqueios regionais. Se os links de novos canais só forem liberados na sua conexão brasileira, execute o BAT ou use um runner próprio no Brasil. Um endereço IP sozinho em um Secret não transforma um runner do GitHub em uma conexão brasileira. Para runner próprio, prefira um repositório privado e uma forma de entrega da lista compatível com a TV.

## Verificar e diagnosticar

- `python -m unittest -v test_gerar_m3u`: testes sem acesso à rede.
- `python gerar_m3u.py --pais BR --workers 6`: varredura completa com teste real.
- `relatorio.json`: procure `encontrados`, `testes`, `canais_na_lista` e o motivo em cada canal.
- Sem FFmpeg, a execução não afirma que um canal está ativo só porque recebeu HTTP 200. Preserva os canais anteriores e reporta validação inconclusiva.
- A lista confirmada é um retrato da última execução; a principal aplica a retenção solicitada.
- Nenhum teste foi feito fisicamente em sua TV. Codec, rede, cache do aplicativo e bloqueios do provedor ainda podem causar falhas no SS IPTV.

## Atualizar o projeto sem conflitos

O workflow usa uma execução por branch e envia commits somente dos arquivos existentes. Se o push for rejeitado por uma atualização concorrente, baixa o estado remoto e **regenera** os arquivos, com até cinco tentativas. Não faz merge/rebase de M3U ou JSON de contadores, evitando corromper o estado. Em caso de falha de coleta, ainda publica o relatório e encerra com erro para que o problema fique visível em Actions.
