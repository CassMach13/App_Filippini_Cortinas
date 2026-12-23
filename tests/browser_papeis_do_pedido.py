"""Teste de navegador do Excel do fornecedor e do papel de retirada: endereço corrigido depois da venda.

Usa os mesmos apoios do browser_envio_equipe.py (porta TEST_PORT, padrão 4178) e precisa de internet para a
biblioteca de planilhas, porque confere o arquivo .xlsx de verdade.
"""
import html
import re
import zipfile

from browser_envio import mudar_orcamento
from browser_envio_equipe import preencher
from browser_lancamento import abrir_sistema, documento, esperar_foco, lancar, sync_playwright

CDN_PLANILHA = "https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js"


def baixar_excel(page):
    with page.expect_download() as baixado:
        page.locator("#btn-baixar-excel-pedido-ao-fornecedor").click()
    with zipfile.ZipFile(baixado.value.path()) as arquivo:
        abas = [arquivo.read(nome).decode("utf-8") for nome in arquivo.namelist() if nome.startswith("xl/worksheets/sheet")]
        textos = arquivo.read("xl/sharedStrings.xml").decode("utf-8") if "xl/sharedStrings.xml" in arquivo.namelist() else ""
    textos = [html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)</t>", texto))) for texto in re.findall(r"<si>(.*?)</si>", textos, re.S)]
    resultado = []
    for aba in abas:
        celulas = {}
        for posicao, tipo, valor in re.findall(r'<c r="([A-Z]+\d+)"[^>]*?(?: t="(\w+)")?[^>]*>.*?<v>([^<]*)</v></c>', aba, re.S):
            celulas[posicao] = textos[int(valor)] if tipo == "s" else html.unescape(valor)
        resultado.append(celulas)
    return resultado


def cabecalho(celulas):
    return {celulas[f"A{linha}"]: celulas[f"B{linha}"] for linha in range(2, 7)}


def ler_papel(page):
    page.locator(".tab").nth(2).click()
    page.locator("#btn-imprimir-instrucoes-ao-instalador").click()
    texto = page.locator("#orcamentoFinal").inner_text()
    page.evaluate("window.onafterprint()")
    page.locator(".tab").nth(1).click()
    assert "Retirada para instalação" in texto
    return texto


def main():
    erros = []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)
        page.route(CDN_PLANILHA, lambda route: route.continue_())
        page.add_script_tag(url=CDN_PLANILHA)
        page.evaluate("window.print = () => {}")

        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        mudar_orcamento(page, {"infoGerais": {
            "nomeCliente": "Ana Conceição", "enderecoCliente": "Rua ANTIGA do cliente, 10",
            "nomeCostureira": "Maria", "enderecoCostureira": "Rua ANTIGA da costura, 2",
        }})
        page.locator("#nomeProdutoAcabado").fill("Cortina Wave")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        lancar(page, "VOIL-01", 7.5)
        page.keyboard.press("Escape")
        page.locator("#modalAdicionarItem").wait_for(state="hidden")
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#btn-confirmar-pedido").click()
        page.wait_for_function("document.getElementById('statusDocumento').textContent.startsWith('Pedido confirmado')")
        congelado = documento(page, "ORC-02")["pedido"]

        # 1. Sem correção, os dois saem como na venda.
        abas = baixar_excel(page)
        assert len(abas) == 1 and "VOIL-01" in abas[0].values(), abas
        dados = cabecalho(abas[0])
        assert (dados["Cliente"], dados["Costureira"], dados["Endereço de entrega"]) == ("Ana Conceição", "Maria", "Rua ANTIGA da costura, 2")
        assert "Rua ANTIGA do cliente, 10" in ler_papel(page)

        # 2. Corrigidos na tela depois da venda, inclusive clicando no Excel sem sair do campo.
        preencher(page, "nomeCliente", "Ana Souza", "Ana Souza")
        preencher(page, "enderecoCliente", "Rua Nova do cliente, 99", "Rua Nova do cliente, 99")
        page.locator("#maisDadosOrcamento summary").click()
        preencher(page, "nomeCostureira", "Joana", "Joana")
        page.locator("#enderecoCostureira").fill("Avenida Nova & Cia, 55")
        abas = baixar_excel(page)
        dados = cabecalho(abas[0])
        assert (dados["Cliente"], dados["Costureira"], dados["Endereço de entrega"]) == ("Ana Souza", "Joana", "Avenida Nova & Cia, 55"), dados
        papel = ler_papel(page)
        assert "Ana Souza" in papel and "Rua Nova do cliente, 99" in papel
        assert "ANTIGA" not in papel + str(abas) and "Conceição" not in papel + str(abas) and "Maria" not in str(abas)

        # 3. Endereço apagado sai como não informado: o antigo não volta sem aviso.
        preencher(page, "enderecoCostureira", "", "")
        preencher(page, "enderecoCliente", "", "")
        abas = baixar_excel(page)
        assert cabecalho(abas[0])["Endereço de entrega"] == "Não informado"
        papel = ler_papel(page)
        assert "Não informado" in papel and "ANTIGA" not in papel + str(abas)

        # O registro da venda continua como foi confirmado.
        assert documento(page, "ORC-02")["pedido"] == congelado
        browser.close()

    assert erros == [], erros
    print("Teste dos papéis do pedido passou: endereço atual no Excel do fornecedor e na retirada, venda preservada.")


if __name__ == "__main__":
    main()
