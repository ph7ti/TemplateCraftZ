# Zabbix Template Builder

Aplicação web gráfica para o time de monitoramento montar templates do Zabbix sem escrever YAML/XML à mão.

## Recursos

- Editor visual com blocos arrastáveis: **item**, **trigger** e **macro**
- Formulário do template: nome, descrição, versão e grupos
- Salvamento local em `templates/store.json`
- Exportação em **YAML** e **XML** compatíveis com Zabbix 6.0+
- Layout responsivo para desktop e celular

## Como executar

```bash
cd zabbix-template-builder
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m backend.app
```

Abra `http://127.0.0.1:5000`.

## Estrutura

```
zabbix-template-builder/
├── backend/        # API Flask + modelo/validação/exportação
├── frontend/       # HTML, CSS e JS do editor gráfico
├── templates/      # Persistência JSON local
└── tests/          # Testes do backend
```

## API

| Método | Rota | Descrição |
| --- | --- | --- |
| GET | `/api/health` | Verifica se a API está ativa |
| GET | `/api/templates` | Lista templates salvos |
| POST | `/api/templates` | Cria template |
| GET | `/api/templates/:id` | Busca template |
| PUT | `/api/templates/:id` | Atualiza template |
| DELETE | `/api/templates/:id` | Remove template |
| POST | `/api/export?format=yaml` | Exporta o template atual em YAML |
| POST | `/api/export?format=xml` | Exporta o template atual em XML |

## Testes

```bash
pytest -q
```
