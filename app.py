from flask import Flask, request, jsonify, render_template, Response
import requests
import os
import io
import csv
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

load_dotenv()

# --- CONFIGURACOES ---
USER_SHEETS = {
    "CARLOS GIL": "1ahFJDRrW0c2K9NdQRSwFY997rwWErHx7s2e5QgLtiec",
    "JAILSON": "19DaYOsG7TQ8JU28BUw4O1pLIt2FC21Fe5O965fxD8io",
    "LEVI": "10Q3AjiWO51Xn0q-qkZKIDZoFB_TjFGqyDDsZO-8129s",
    "MOABE": "1k-hCb8RHqH_SyK9U57fUcWd33dPenHanO15FoevOVpM",
    "THAINARA": "1s_uhtWoBIn2xYYW88cRMTOPVF3p3QNQQPmuC_eXpiRE",
    "THIAGO": "12kj9kfEbX95VzbwbKqJeWrzbGTXYhC1Nr_i4ellCT-A"
}
LOG_SPREADSHEET_ID = "14fiViiGah9e7I9U3bun8rCn3HsVTkZsmfDrkQAiqvBU"
LOG_SHEET_NAME = "Cópia de Sistema de Atualização Cadastral"
SERVICE_ACCOUNT_FILE = 'usabilidade-chromebooks-0319327c5e4f.json'
ADMIN_USER_EMAIL = 'gaust@seduc.to.gov.br'
URL_BASE_SEDUC = "https://sisergon.seduc.to.gov.br/sisErgon/api"
URL_LOGIN_SEDUC = URL_BASE_SEDUC + "/auth/login"
URL_BUSCA_CPF_SEDUC = URL_BASE_SEDUC + "/pessoa/v1/cpf"
USUARIO_SEDUC = os.environ.get('SEDUC_USER')
SENHA_SEDUC = os.environ.get('SEDUC_PASSWORD')
# --------------------

app = Flask(__name__)
admin_service, sheets_service = None, None
sessions = {user: {'success': [], 'emails': set()} for user in USER_SHEETS.keys()}

def fazer_login_seduc():
    try:
        print("   - Renovando token de login da Seduc...")
        payload = {"login": USUARIO_SEDUC, "password": SENHA_SEDUC}
        response = requests.post(URL_LOGIN_SEDUC, json=payload, timeout=15)
        response.raise_for_status()
        token = response.json().get("token")
        if token:
            print("   + Token renovado com sucesso.")
            return token
        return None
    except Exception as e:
        print(f"!!! ERRO CRITICO AO FAZER LOGIN NA SEDUC: {e}"); return None

def get_google_service(api_name, api_version, scopes):
    try:
        creds = service_account.Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=scopes, subject=ADMIN_USER_EMAIL)
        return build(api_name, api_version, credentials=creds)
    except Exception as e:
        print(f"!!! ERRO [get_google_service]: {e}"); return None

def verificar_email_google(service, email):
    try:
        service.users().get(userKey=email).execute(); return True
    except HttpError as e:
        if e.resp.status == 404: return False
        return 'ERRO'
    except Exception: return 'ERRO'

def buscar_por_cpf_seduc(token, cpf):
    if not token: return None
    url = f"{URL_BUSCA_CPF_SEDUC}/{cpf}"
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    try:
        response = requests.get(url, headers=headers, timeout=15); response.raise_for_status()
        data = response.json(); return data[0] if isinstance(data, list) and data else data
    except Exception: return None

def formatar_dados(dados_servidor):
    try:
        nome = dados_servidor.get("nome", ""); cpf = dados_servidor.get("cpf", ""); dn_raw = dados_servidor.get("dataNascimento", ""); dn = dn_raw[:10] if dn_raw else ""
        org_path = "/"; domain = "@seduc.to.gov.br"
        if not dados_servidor.get('vinculos'): return None
        v = dados_servidor.get('vinculos')[0]; nf = v.get("numeroFuncional", "")
        categoria = v.get("categoria", "")
        if categoria == 'MAGISTERIO': org_path = "/Professores"; domain = "@professor.to.gov.br"
        setor_info = v.get("setorExercicio") or v.get("setorLotacao")
        if setor_info: sn, ss, r = setor_info.get("nome", ""), setor_info.get("sigla", ""), setor_info.get("regional", {}).get("nome", "")
        else: sn, ss, r = v.get("setorNome", ""), v.get("setorSigla", ""), v.get("regional", "")
        pn = nome.split()
        if not pn: p_nome, u_nome, r_nome = "Servidor", "SemNome", ""
        else: p_nome, r_nome, u_nome = pn[0], " ".join(pn[1:]), pn[-1] if len(pn) > 1 else ""
        email = f"{p_nome.lower()}.{u_nome.lower()}{domain}"; senha = datetime.now().strftime("%d%m%Y")
        return [p_nome, r_nome, email, senha, org_path, "", "", "", "", cpf, dn, nf, sn, ss, r, "TRUE", "FALSE"]
    except Exception as e:
        print(f"!!! ERRO [formatar_dados]: {e}"); return None

@app.route('/')
def index():
    return render_template('index.html', user_sheets=USER_SHEETS)

@app.route('/processar_cpf', methods=['POST'])
def processar_cpf():
    user = request.json.get('user'); cpf = request.json.get('cpf'); spreadsheet_id = USER_SHEETS.get(user)
    if not all([user, cpf, spreadsheet_id]): return jsonify({'status': 'error', 'message': 'Dados inválidos.'}), 400
    
    token_seduc = fazer_login_seduc()
    if not token_seduc: return jsonify({'status': 'error', 'message': 'Falha no login com a Seduc. Tente novamente.'})

    dados_servidor = buscar_por_cpf_seduc(token_seduc, cpf)
    if not dados_servidor: return jsonify({'status': 'error', 'message': 'Servidor não encontrado.'})
    
    dados_formatados = formatar_dados(dados_servidor)
    if not dados_formatados: return jsonify({'status': 'error', 'message': 'Erro ao formatar dados do servidor.'})
    
    email_base, email_final, contador = dados_formatados[2], dados_formatados[2], 2
    while True:
        google_check = verificar_email_google(admin_service, email_final)
        if google_check == 'ERRO': return jsonify({'status': 'error', 'message': 'Erro de comunicação com Google.'})
        is_duplicate = email_final in sessions[user]['emails']
        if google_check or is_duplicate:
            base, dominio = email_base.split('@'); email_final = f"{base}{contador}@{dominio}"; contador += 1
        else: break
    
    dados_formatados[2] = email_final
    try:
        sheets_service.spreadsheets().values().append(spreadsheetId=spreadsheet_id, range='A1', valueInputOption='USER_ENTERED', body={'values': [dados_formatados]}).execute()
        sessions[user]['emails'].add(email_final)
        sessions[user]['success'].append(dados_formatados) # Salva dados completos para o log
        return jsonify({'status': 'success', 'message': f"Sucesso: {dados_formatados[0]} adicionado com e-mail {email_final}"})
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Falha ao adicionar na planilha: {e}'})

@app.route('/registrar_e_baixar', methods=['POST'])
def registrar_e_baixar():
    user = request.json.get('user'); spreadsheet_id = USER_SHEETS.get(user)
    if not spreadsheet_id: return jsonify({'status': 'error', 'message': 'Usuário inválido.'}), 400

    successful_creations = sessions[user]['success']
    if successful_creations:
        log_rows = []
        for data in successful_creations:
            log_rows.append([datetime.now().strftime("%d/%m/%Y %H:%M:%S"), data[2], '', '', data[9], data[10], data[11], data[12], data[13], data[14]])
        try:
            sheets_service.spreadsheets().values().append(spreadsheetId=LOG_SPREADSHEET_ID, range=f"'{LOG_SHEET_NAME}'!A1", valueInputOption='USER_ENTERED', body={'values': log_rows}).execute()
        except Exception as e:
            return jsonify({'status': 'error', 'message': f'Erro ao registrar logs: {e}'})

    try:
        result = sheets_service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range='A1:Q').execute()
        values = result.get('values', []); si = io.StringIO(); cw = csv.writer(si); cw.writerows(values); output = si.getvalue()
        return Response(output, mimetype="text/csv", headers={"Content-disposition": f"attachment; filename=criacao_emails_{user.lower()}.csv"})
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Erro ao gerar CSV: {e}'})

@app.route('/limpar_planilha', methods=['POST'])
def limpar_planilha_route():
    user = request.json.get('user'); spreadsheet_id = USER_SHEETS.get(user)
    if not spreadsheet_id: return jsonify({'status': 'error', 'message': 'Usuário inválido.'}), 400
    try:
        sheets_service.spreadsheets().values().clear(spreadsheetId=spreadsheet_id, range='A2:Q').execute()
        sessions[user] = {'success': [], 'emails': set()}
        return jsonify({'status': 'success', 'message': f'Planilha de {user} limpa com sucesso!'})
    except Exception as e: return jsonify({'status': 'error', 'message': f'Erro ao limpar planilha: {e}'})

if __name__ == '__main__':
    print("Iniciando serviços do Google...")
    admin_service = get_google_service('admin', 'directory_v1', ['https://www.googleapis.com/auth/admin.directory.user.readonly'])
    sheets_service = get_google_service('sheets', 'v4', ['https://www.googleapis.com/auth/spreadsheets'])
    if admin_service and sheets_service:
        print("Servidor pronto! Acesse http://127.0.0.1:5000 no seu navegador.")
        app.run(debug=True, host='0.0.0.0')
    else:
        print("\n!!! FALHA AO INICIALIZAR OS SERVIÇOS DO GOOGLE. O servidor não será iniciado.")