# Portal Alcance — primeira versão funcional

Aplicativo servidor Python 3.11+ com SQLite, sem bibliotecas externas. Não abra site.html diretamente: execute o servidor. Não exponha o servidor de desenvolvimento à internet nem use dados reais nesta instalação de avaliação.

## Executar localmente

No terminal, entre na pasta extraída. Em macOS/Linux:

```sh
export ALCANCE_ADMIN_EMAIL='admin@alcance.local'
read -rs -p 'Senha inicial (12+ caracteres): ' ALCANCE_ADMIN_PASSWORD; echo
export ALCANCE_ADMIN_PASSWORD
python3 app.py
```

Use Bash para os comandos acima. No Windows PowerShell, configure `ALCANCE_ADMIN_EMAIL` e `ALCANCE_ADMIN_PASSWORD` como variáveis de ambiente da sessão e execute `py app.py`.

Abra http://127.0.0.1:8080 e clique em Área do cliente. A conta administrativa é criada somente na primeira execução de um banco vazio. Não reutilize a senha de teste. O banco fica em `alcance.sqlite3` por padrão, fora de qualquer rota de arquivos públicos. Para mudar o local, configure `ALCANCE_DB`. Não compartilhe o arquivo do banco.

## Primeiro fluxo

1. Cadastre um cliente e crie uma oportunidade com responsável e data de retorno.
2. Preencha briefing, escopo, versão, valor e validade da proposta. Mova para Proposta em avaliação.
3. Registre a venda com um PDF de contrato já assinado. O projeto é criado e o contrato fica disponível ao cliente vinculado. O sistema não verifica assinatura digital.
4. Em Criar acesso, cadastre o usuário com papel cliente e selecione o cadastro correspondente. Abra uma sessão separada para testar.
5. Pelo acesso do cliente, crie um pedido. No painel de compras, registre o valor e envie para aprovação. O cliente aprova; a equipe converte o pedido em compra.
6. Registre parcelas e os PDFs de entrega. Na visão de produção, atualize a fase e o próximo marco. O cliente pode aprovar a entrega ou pedir um ajuste.

Valores são informados em centavos: 250000 representa R$ 2.500,00. PDFs de até 4 MB são armazenados no banco, e baixados por rota autenticada. Entrega, pedido, compra e parcela conservam registros separados. Não inclua notas internas nos campos visíveis ao cliente.

Para o WhatsApp, defina `ALCANCE_WHATSAPP` com código do país, DDD e número, somente dígitos, e reinicie. Sem a configuração não aparece botão de WhatsApp. O site mantém o contato pelo Instagram. O botão não importa conversas para o CRM. As oportunidades são cadastradas pela equipe.

## Testes

Execute `python3 test_portal.py` (ou `py test_portal.py` no Windows). O cenário usa banco temporário e servidor local. Abrange o fluxo comercial, criação única do projeto, acesso a PDF, isolamento entre clientes, proteção das ações, pedido independente, aprovação, compra e atualização de entrega. O número e a senha dentro do teste são exclusivamente fictícios.

## Limites e preparação para produção

- Não publicado. O servidor padrão Python é para avaliação local, não para tráfego público. Para produção, implante sob servidor de aplicação apropriado, HTTPS e cookies Secure, com revisão do modelo de acesso interno, gestão de contas e recuperação de senhas.
- Configure backups consistentes e teste a restauração. Não copie às cegas o arquivo SQLite aberto durante operações. Defina auditoria, retenção, monitoramento e processo para desligar acessos e tratar documentos.
- Não inclui assinatura eletrônica integrada, emissão de notas, cobrança automática, cadastro de fornecedores, sincronização com RD Station, notificações ou captura automática de leads. O financeiro registra parcelas e status manualmente. O campo de proposta guarda referência e valor, não envia uma proposta ao cliente.
- Antes de operar com clientes reais, valide permissões, carga, segurança e requisitos de privacidade em homologação. Mídia volumosa e galerias de fotos/vídeos devem ter armazenamento privado próprio.
