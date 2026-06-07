import requests

# === Configurações da API ===
URL_BASE = "https://sisergon.seduc.to.gov.br/sisErgon/api"
URL_LOGIN = f"{URL_BASE}/auth/login"
URL_BUSCA_CPF = f"{URL_BASE}/pessoa/v1/cpf"
URL_BUSCA_NOME = f"{URL_BASE}/pessoa/v1/nome"

# === Informações de login ===
USUARIO = "gadsg@seduc.to.gov.br"
SENHA = "02305.gadsg"

# ======== FUNÇÕES ========= #

def fazer_login():
    """Faz login e retorna o token de autenticação."""
    payload = {"login": USUARIO, "password": SENHA}
    try:
        response = requests.post(URL_LOGIN, json=payload)
        response.raise_for_status()
        dados = response.json()
        token = dados.get("token")
        if not token:
            print("⚠ Token não encontrado na resposta.")
        return token
    except requests.RequestException as e:
        print("❌ Erro na requisição de login:", e)
        return None


def buscar_por_cpf(token, cpf):
    """Busca pessoa pelo CPF."""
    url = f"{URL_BUSCA_CPF}/{cpf}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        return response.json()
    except requests.HTTPError:
        print(f"❌ Erro HTTP: {response.status_code}")
        print(response.text)
    except Exception as e:
        print("❌ Erro ao buscar pessoa:", e)
    return None


def buscar_por_nome(token, nome):
    """Busca pessoa pelo nome."""
    url = f"{URL_BUSCA_NOME}/{nome}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        return response.json()
    except requests.HTTPError:
        print(f"❌ Erro HTTP: {response.status_code}")
        print(response.text)
    except Exception as e:
        print("❌ Erro ao buscar pessoa:", e)
    return None


def exibir_resultado(resultado):
    """Formata e exibe o resultado da busca."""
    if isinstance(resultado, list):
        for item in resultado:
            print(item)
    elif isinstance(resultado, dict):
        for k, v in resultado.items():
            print(f"{k}: {v}")
    else:
        print("⚠ Formato de resposta inesperado:", resultado)


# ======== PROGRAMA PRINCIPAL ========= #

def main():
    token = fazer_login()
    if not token:
        print("❌ Login falhou.")
        return

    escolha = input("Deseja buscar por (1) CPF ou (2) Nome? ").strip()

    if escolha == "1":
        cpf = input("Digite o CPF (somente números): ").strip().replace(".", "").replace("-", "")
        resultado = buscar_por_cpf(token, cpf)

    elif escolha == "2":
        nome = input("Digite o nome: ").strip()
        resultado = buscar_por_nome(token, nome)

    else:
        print("❌ Opção inválida.")
        return

    if resultado:
        print("\n📌 Resultado da busca:")
        exibir_resultado(resultado)
    else:
        print("Nenhum dado encontrado.")


if __name__ == "__main__":
    main()
