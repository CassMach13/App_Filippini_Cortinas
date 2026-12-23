"""Teste de navegador do envio à costureira e ao instalador: celulares, mensagem no WhatsApp e PDF.

Usa os mesmos apoios do browser_envio.py (porta TEST_PORT, padrão 4178) e também precisa de internet.
"""
import re

from browser_envio import CDN_PDF, VALOR, baixar, esperar_pdf, fechar, link, mudar_orcamento
from browser_lancamento import MOCK, abrir_sistema, documento, esperar_foco, lancar, sync_playwright

BOTOES = ("#btn-enviar-costureira", "#btn-enviar-instalador")
INTERNO = re.compile(r"R\$|comiss|custo|margem|markup|fornecedor|l[ií]quid|arquiteto|SEGREDO|98765|250,00", re.I)
DO_CLIENTE = re.compile(r"Ana|Conceição|Acácias|laje|20/01/2027|João")


def abrir(page, tipo):
    page.locator(f"#btn-enviar-{tipo}").click()
    page.locator("#modalEnviar").wait_for(state="visible")
    return page.locator("#mensagemEnvio").input_value()


def preencher(page, campo, valor, gravado):
    page.locator(f"#{campo}").fill(valor)
    page.locator(f"#{campo}").press("Tab")
    page.wait_for_function(
        f"([campo, valor]) => {MOCK}.lerDiretamente('orcamentos', 'ORC-02').infoGerais[campo] === valor", arg=[campo, gravado])


def main():
    erros = []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)
        page.route(CDN_PDF, lambda route: route.continue_())

        # 1. Orçamento antigo, sem os campos novos: abre com eles vazios e não é regravado.
        assert "celularCostureira" not in documento(page, "ORC-01")["infoGerais"]
        antigo = documento(page, "ORC-01")
        page.locator("#maisDadosOrcamento summary").click()
        for campo in ("celularCostureira", "celularInstalador"):
            assert page.locator(f"#{campo}").input_value() == ""
            # Sem Tab: o endereço, logo depois, é um campo antigo que grava vazio ao ser só visitado.
            page.locator(f"#{campo}").evaluate("campo => { campo.focus(); campo.blur(); }")
        page.wait_for_timeout(200)
        assert documento(page, "ORC-01") == antigo, {
            c: v for c, v in documento(page, "ORC-01")["infoGerais"].items() if antigo["infoGerais"].get(c) != v}

        # 2. Celulares: gravados só com dígitos, com link de conversa e aviso quando falta o DDD.
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        assert documento(page, "ORC-02")["infoGerais"]["celularCostureira"] == ""
        preencher(page, "nomeCostureira", "Maria", "Maria")
        preencher(page, "celularCostureira", "11 95555-4444", "5511955554444")
        assert page.locator("#celularCostureira").input_value() == "(11) 95555-4444"
        assert page.locator("#whatsappCostureira").get_attribute("href") == "https://wa.me/5511955554444"
        preencher(page, "enderecoCostureira", "Rua da Costura, 2", "Rua da Costura, 2")
        preencher(page, "nomeInstalador", "João", "João")
        page.locator("#celularInstalador").fill("93333-2222")
        page.locator("#celularInstalador").press("Tab")
        assert "com DDD" in page.locator("#ajudaCelularInstalador").inner_text()
        assert page.locator("#whatsappInstalador").get_attribute("href") is None
        assert documento(page, "ORC-02")["infoGerais"]["celularInstalador"] == ""
        preencher(page, "celularInstalador", "(11) 93333-2222", "5511933332222")

        # 3. Só aparece depois de virar pedido.
        mudar_orcamento(page, {
            "infoGerais": {
                "nomeCliente": "Ana Conceição", "enderecoCliente": "Rua das Acácias, 10", "celularCliente": "5511987654321",
                "nomeComissionado": "SEGREDO Arquiteto", "observacaoFollowUp": "SEGREDO follow-up", "dataInstalacao": "2027-01-20",
                "observacoesGerais": "SEGREDO geral",
            },
            "infoComercial": {"percentualComissao": 10, "descontoGlobal": 7, "observacoesComerciais": "SEGREDO comercial"},
            "valoresInstalacao": {"Sala": 250},
        })
        page.locator("#nomeProdutoAcabado").fill("Cortina Wave")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#observacoesProdutoAcabado").evaluate("campo => { campo.value = 'Fixar na laje\\nLevar escada'; }")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        for termo, quantidade in [("VOIL-01", 7.5), ("SUP-2V", 3), ("CONF-3", 2.66)]:
            lancar(page, termo, quantidade)
        page.keyboard.press("Escape")
        page.locator("#modalAdicionarItem").wait_for(state="hidden")
        assert page.locator("#btn-enviar-cliente").is_enabled()
        assert all(page.locator(botao).is_hidden() for botao in BOTOES)
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#btn-confirmar-pedido").click()
        page.wait_for_function("document.getElementById('statusDocumento').textContent.startsWith('Pedido confirmado')")
        assert all(page.locator(botao).is_visible() for botao in BOTOES)
        assert "95555" not in str(documento(page, "ORC-02")["pedido"]), "o pedido congelado mantém o formato aceito pelas regras"
        antes = documento(page, "ORC-02")

        # 4. Costureira: itens, medidas e entrega; nada do cliente nem do instalador.
        mensagem = abrir(page, "costureira")
        assert page.locator("#tituloEnvio").inner_text() == "Enviar à Costureira"
        assert page.locator("#tituloPdfEnvio").inner_text() == "2. PDF da costura"
        assert page.locator("#destinatarioEnvio").inner_text() == "Para Maria, (11) 95555-4444."
        assert page.locator("#avisoEnvio").inner_text() == ""
        assert mensagem == (
            "Olá, Maria! Tudo bem?\n\nSegue o pedido ORC-02 da Filippini Cortinas para costura:\n\n"
            "Entrega do material: Rua da Costura, 2\n\n*Cortina Wave (Sala)*\n"
            "- 7,5 m: VOIL-01 Voil Shantung larg. 3,00m, Branco\n- 3 un.: SUP-2V Suporte curvo para 2 varões, Fumê\n"
            "- 2,66 m: CONF-3 Confecção com forro por ml do vão\n\n"
            "Qualquer dúvida, é só me chamar.\nMarcello Machado\nFilippini Cortinas"
        ), mensagem
        assert link(page) == ("https://wa.me/5511955554444", mensagem)
        esperar_pdf(page)
        nome, leitor, texto = baixar(page)
        assert nome == "Costura_ORC-02.pdf" and leitor.metadata.title == "Costura - Pedido ORC-02"
        for trecho in ("Maria", "Entrega do material: Rua da Costura, 2", "Cortina Wave (Sala)", "VOIL-01", "7,5 m", "2,66 m", "3 un."):
            assert trecho in texto, (trecho, texto)
        for conteudo in (mensagem, texto):
            assert not INTERNO.search(conteudo), INTERNO.findall(conteudo)
            assert not DO_CLIENTE.search(conteudo), DO_CLIENTE.findall(conteudo)
        fechar(page)

        # 5. Instalador: cliente, endereço, data e instruções; nenhum valor nem o celular do cliente.
        mensagem = abrir(page, "instalador")
        assert page.locator("#tituloEnvio").inner_text() == "Enviar ao Instalador"
        assert page.locator("#destinatarioEnvio").inner_text() == "Para João, (11) 93333-2222."
        assert "Cliente: Ana Conceição\nEndereço: Rua das Acácias, 10\nData da instalação: 20/01/2027\n\n*Cortina Wave (Sala)*\n" in mensagem
        assert "\nInstruções: Fixar na laje\nLevar escada\n" in mensagem
        assert link(page) == ("https://wa.me/5511933332222", mensagem)
        esperar_pdf(page)
        nome, leitor, texto = baixar(page)
        assert nome == "Instalacao_ORC-02.pdf" and len(leitor.pages) == 1
        for trecho in ("Instalação - Pedido ORC-02", "Ana Conceição", "Rua das Acácias, 10", "20/01/2027", "SUP-2V", "Fixar na laje", "Levar escada"):
            assert trecho in texto, (trecho, texto)
        for conteudo in (mensagem, texto):
            assert not INTERNO.search(conteudo), INTERNO.findall(conteudo)
            assert "Costura, 2" not in conteudo and "Maria" not in conteudo
        fechar(page)
        assert documento(page, "ORC-02") == antes, "enviar não altera o pedido"

        # 6. Celular trocado depois da venda vale na hora, mesmo clicando direto em enviar.
        page.locator("#celularInstalador").fill("11 94444-1111")
        abrir(page, "instalador")
        assert link(page)[0] == "https://wa.me/5511944441111"
        fechar(page)
        page.wait_for_function(f"() => {MOCK}.lerDiretamente('orcamentos', 'ORC-02').infoGerais.celularInstalador === '5511944441111'")
        assert documento(page, "ORC-02")["pedido"] == antes["pedido"]

        # 7. Faltando dados, a janela avisa; o envio ao cliente volta com título e valores próprios.
        info = documento(page, "ORC-02")
        info["infoGerais"].update(enderecoCostureira="", celularCostureira="", nomeCostureira="")
        info["pedido"]["costureira"] = {"nome": "", "enderecoEntrega": ""}
        mudar_orcamento(page, info)
        mensagem = abrir(page, "costureira")
        assert mensagem.startswith("Olá! Tudo bem?\n\nSegue o pedido ORC-02")
        assert page.locator("#avisoEnvio").inner_text() == "Falta o endereço de entrega do material neste pedido."
        assert "sem celular cadastrado" in page.locator("#destinatarioEnvio").inner_text()
        assert link(page)[0] == "https://wa.me/"
        fechar(page)
        mensagem = abrir(page, "cliente")
        assert page.locator("#tituloEnvio").inner_text() == "Enviar ao Cliente"
        assert page.locator("#tituloPdfEnvio").inner_text() == "2. PDF da proposta"
        assert page.locator("#avisoEnvio").inner_text() == ""
        assert VALOR.search(mensagem) and link(page)[0] == "https://wa.me/5511987654321"
        fechar(page)
        assert erros == [], erros
        browser.close()

        # 8. PDF lento: fechar a janela do cliente e abrir a da costureira nunca entrega o arquivo do cliente.
        browser, page = abrir_sistema(playwright, erros)
        pedido = {**info, "id": "ORC-01"}
        pedido["pedido"]["orcamentoId"] = "ORC-01"
        mudar_orcamento(page, pedido, "ORC-01")
        segurados = []
        page.route(CDN_PDF, lambda route: segurados.append(route))
        abrir(page, "cliente")
        page.wait_for_timeout(300)
        fechar(page)
        abrir(page, "costureira")
        page.unroute(CDN_PDF)
        page.route(CDN_PDF, lambda route: route.continue_())
        for route in segurados:
            route.continue_()
        esperar_pdf(page)
        nome, _, texto = baixar(page)
        assert nome == "Costura_ORC-01.pdf" and not VALOR.search(texto) and "Ana" not in texto
        fechar(page)

        # 9. No celular os botões e a janela cabem sem rolagem lateral; pedido cancelado não é enviado.
        page.set_viewport_size({"width": 390, "height": 844})
        abrir(page, "instalador")
        assert page.evaluate("""() => {
            const janela = document.querySelector('#modalEnviar .modal-content');
            return janela.scrollWidth <= janela.clientWidth + 1
                && document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1;
        }""")
        fechar(page)
        cancelado = documento(page, "ORC-01")
        cancelado["pedido"]["cancelamento"] = {"canceladoEm": "2026-12-23T12:00:00.000Z", "canceladoPor": "u", "motivo": "x"}
        mudar_orcamento(page, cancelado, "ORC-01")
        assert all(page.locator(botao).is_hidden() for botao in BOTOES)
        for botao in BOTOES:
            page.locator(botao).evaluate("botao => { botao.hidden = false; botao.click(); }")
            assert "Pedido cancelado" in page.locator("#app-notification").inner_text()
            assert page.locator("#modalEnviar").is_hidden()
        browser.close()

    assert erros == [], erros
    print("Teste do envio à equipe passou: celulares, sigilo, mensagens, PDF, falhas e celular validados.")


if __name__ == "__main__":
    main()
