"""Teste de navegador do envio ao cliente: mensagem no WhatsApp e PDF da proposta.

Usa o Firebase simulado e o catálogo do browser_lancamento.py (porta TEST_PORT, padrão 4178). As bibliotecas
do PDF vêm do endereço real, para conferir também a assinatura (integrity); por isso precisa de internet.
"""
import re
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

from pypdf import PdfReader

from browser_lancamento import MOCK, abrir_sistema, documento, esperar_foco, lancar, sync_playwright

VALOR = re.compile(r"R\$\s*([\d.]+,\d{2})")
CDN_PDF = re.compile(r"https://cdnjs\.cloudflare\.com/ajax/libs/jspdf")
INTERNO = re.compile(r"comiss|custo|margem|markup|fornecedor|l[ií]quid|arquiteto|SEGREDO", re.I)


def mudar_orcamento(page, campos, orcamento_id="ORC-02"):
    """Grava no banco simulado, como se outro aparelho tivesse alterado o orçamento."""
    atual = documento(page, orcamento_id)
    for grupo, dados in campos.items():
        atual[grupo] = {**(atual.get(grupo) or {}), **dados} if isinstance(dados, dict) else dados
    page.evaluate(f"([id, dados]) => {MOCK}.escreverDiretamente('orcamentos', id, dados)", [orcamento_id, atual])


def abrir_envio(page, botao="#btn-enviar-cliente"):
    page.locator(botao).click()
    page.locator("#modalEnviarCliente").wait_for(state="visible")


def esperar_pdf(page):
    page.wait_for_function("document.getElementById('statusPdfCliente').textContent.startsWith('PDF pronto')", timeout=30000)


def fechar(page):
    page.keyboard.press("Escape")
    page.locator("#modalEnviarCliente").wait_for(state="hidden")


def link(page):
    partes = urlsplit(page.locator("#btn-abrir-whatsapp-cliente").get_attribute("href"))
    return f"{partes.scheme}://{partes.netloc}{partes.path}", parse_qs(partes.query)["text"][0]


def baixar(page):
    with page.expect_download() as baixado:
        page.locator("#btn-baixar-pdf").click()
    with open(baixado.value.path(), "rb") as arquivo:
        leitor = PdfReader(BytesIO(arquivo.read()))
    return baixado.value.suggested_filename, leitor, "\n".join(pagina.extract_text() for pagina in leitor.pages)


def main():
    erros = []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)
        page.context.route("https://wa.me/**", lambda route: route.fulfill(body="WhatsApp simulado", content_type="text/plain"))
        carregadas = []
        page.on("request", lambda pedido: carregadas.append(pedido.url) if CDN_PDF.match(pedido.url) else None)

        # 1. Sem itens não há o que enviar, e o motivo aparece no botão.
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        for botao in ("#btn-enviar-cliente", "#btn-enviar-proposta"):
            assert page.locator(botao).is_disabled()
            assert "pelo menos um item" in page.locator(botao).get_attribute("title")

        # Orçamento com comissão, desconto, instalação e anotações internas.
        mudar_orcamento(page, {
            "infoGerais": {
                "nomeCliente": "Ana Conceição", "enderecoCliente": "Rua das Acácias, 10", "celularCliente": "5511987654321",
                "nomeComissionado": "SEGREDO Arquiteto", "observacaoFollowUp": "SEGREDO follow-up", "prazoEntrega": "30 dias",
                "prazoValidade": "2027-01-10", "dataOrcamento": "2026-12-23",
            },
            "infoComercial": {"percentualComissao": 10, "descontoGlobal": 7, "condicaoPagamento": "2x sem juros", "formaPagamento": "PIX"},
            "valoresInstalacao": {"Sala": 250},
        })
        page.locator("#nomeProdutoAcabado").fill("Cortina Wave")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#observacoesProdutoAcabado").evaluate("campo => { campo.value = 'SEGREDO do instalador'; }")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        for termo, quantidade in [("VOIL-01", 7.5), ("SUP-2V", 3), ("CONF-3", 2.66)]:
            lancar(page, termo, quantidade)
        page.keyboard.press("Escape")
        page.locator("#modalAdicionarItem").wait_for(state="hidden")
        assert page.locator("#btn-enviar-cliente").is_enabled()
        assert carregadas == [], "as bibliotecas do PDF só podem ser carregadas na hora de enviar"
        antes = documento(page, "ORC-02")

        # 2. Sem internet para o PDF, a mensagem continua disponível e dá para tentar de novo.
        page.route(CDN_PDF, lambda route: route.abort())
        abrir_envio(page)
        page.locator("#btn-tentar-pdf").wait_for(state="visible")
        assert "Não foi possível preparar o PDF" in page.locator("#statusPdfCliente").inner_text()
        assert page.locator("#btn-baixar-pdf").is_disabled()
        assert link(page)[0] == "https://wa.me/5511987654321"

        # 3. Biblioteca adulterada no caminho é recusada pela assinatura.
        page.unroute(CDN_PDF)
        page.route(CDN_PDF, lambda route: route.fulfill(
            body="window.__adulterada = true;", content_type="text/javascript", headers={"Access-Control-Allow-Origin": "*"}))
        page.locator("#btn-tentar-pdf").click()
        page.wait_for_function("document.getElementById('statusPdfCliente').textContent.startsWith('Não foi possível')")
        page.locator("#btn-tentar-pdf").wait_for(state="visible")
        assert page.evaluate("window.__adulterada") is None

        # 4. Com a biblioteca verdadeira, a nova tentativa deixa o PDF pronto.
        page.unroute(CDN_PDF)
        page.route(CDN_PDF, lambda route: route.continue_())
        page.locator("#btn-tentar-pdf").click()
        esperar_pdf(page)
        assert not page.locator("#btn-tentar-pdf").is_visible()
        fechar(page)

        # 5. Mensagem: destinatário, conteúdo e link acompanhando a edição.
        abrir_envio(page)
        assert page.locator("#destinatarioEnvio").inner_text() == "Para Ana Conceição, (11) 98765-4321."
        assert page.evaluate("document.activeElement.id") == "btn-abrir-whatsapp-cliente"
        mensagem = page.locator("#mensagemCliente").input_value()
        assert mensagem.startswith("Olá, Ana Conceição! Tudo bem?\n\nSegue o orçamento ORC-02 da Filippini Cortinas:\n\n- Cortina Wave (Sala): R$ ")
        assert "Prazo de entrega: 30 dias\nValidade: 10/01/2027" in mensagem
        assert not INTERNO.search(mensagem), mensagem
        assert link(page) == ("https://wa.me/5511987654321", mensagem)
        page.locator("#mensagemCliente").fill("Oi, Ana & família! 100% pronto + frete #1")
        assert link(page)[1] == "Oi, Ana & família! 100% pronto + frete #1"
        with page.context.expect_page() as nova:
            page.locator("#btn-abrir-whatsapp-cliente").click()
        nova.value.wait_for_url(re.compile(r"^https://wa\.me/5511987654321\?text=Oi(,|%2C)%20Ana%20%26%20"))
        nova.value.close()
        assert page.locator("#modalEnviarCliente").is_visible(), "a janela continua aberta para o segundo passo"

        # 6. PDF: mesmos valores da proposta impressa, acentos legíveis e nada interno.
        esperar_pdf(page)
        assert "1 página" in page.locator("#statusPdfCliente").inner_text()
        nome, leitor, texto = baixar(page)
        assert nome == "Orcamento_ORC-02_Ana Conceição_23-12-2026.pdf"
        assert len(leitor.pages) == 1
        assert leitor.metadata.title == "Orçamento ORC-02"
        impressa = page.locator("#orcamentoFinal").evaluate("e => e.textContent")
        assert len(set(VALOR.findall(impressa))) >= 5
        assert set(VALOR.findall(texto)) == set(VALOR.findall(impressa)), (VALOR.findall(texto), VALOR.findall(impressa))
        assert set(VALOR.findall(mensagem)) == set(VALOR.findall(impressa))
        for trecho in ("Ana Conceição", "Rua das Acácias, 10", "Validade: 10/01/2027", "Cortina Wave (Sala)", "instalação é pago diretamente"):
            assert trecho in texto, (trecho, texto)
        assert "VOIL-01" not in texto, "o formato reduzido não lista os componentes"
        assert not INTERNO.search(texto), INTERNO.findall(texto)
        fechar(page)

        # 7. Menu Compartilhar: aparece só quando o aparelho aceita arquivos e recebe o PDF pronto.
        page.evaluate("""() => {
            window.__compartilhados = [];
            window.__erroAoCompartilhar = null;
            navigator.canShare = ({ files }) => files?.[0]?.type === 'application/pdf';
            navigator.share = async dados => {
                if (window.__erroAoCompartilhar) throw new DOMException('x', window.__erroAoCompartilhar);
                window.__compartilhados.push([dados.files[0].name, dados.files[0].size, navigator.userActivation.isActive]);
            };
        }""")
        abrir_envio(page)
        esperar_pdf(page)
        page.locator("#btn-compartilhar-pdf").click()
        page.wait_for_function("window.__compartilhados.length === 1")
        [[nome_enviado, tamanho, com_toque]] = page.evaluate("window.__compartilhados")
        assert nome_enviado == nome and tamanho > 20000 and com_toque
        notificacao = page.locator("#app-notification")
        page.evaluate("window.__erroAoCompartilhar = 'AbortError'")
        page.locator("#btn-compartilhar-pdf").click()
        page.wait_for_timeout(200)
        assert "Compartilhar" not in notificacao.inner_text(), "desistir não é erro"
        page.evaluate("window.__erroAoCompartilhar = 'NotAllowedError'")
        page.locator("#btn-compartilhar-pdf").click()
        page.wait_for_function("document.getElementById('app-notification').textContent.includes('Baixar PDF')")
        fechar(page)
        page.evaluate("() => { navigator.canShare = () => false; }")
        abrir_envio(page)
        esperar_pdf(page)
        assert not page.locator("#btn-compartilhar-pdf").is_visible()
        fechar(page)
        assert documento(page, "ORC-02") == antes, "enviar não altera o orçamento"

        # 8. Formato detalhado, pela aba da proposta, com e sem valores por item.
        page.locator("#btn-tab-2").click()
        page.locator("#modoProposta").select_option("detalhada")
        abrir_envio(page, "#btn-enviar-proposta")
        esperar_pdf(page)
        _, _, detalhado = baixar(page)
        impressa = page.locator("#orcamentoFinal").evaluate("e => e.textContent")
        assert all(codigo in detalhado for codigo in ("VOIL-01", "SUP-2V", "CONF-3")) and "2,66" in detalhado
        assert set(VALOR.findall(detalhado)) == set(VALOR.findall(impressa))
        assert not INTERNO.search(detalhado), INTERNO.findall(detalhado)
        fechar(page)
        page.locator("#mostrarValoresItens").uncheck()
        abrir_envio(page, "#btn-enviar-proposta")
        esperar_pdf(page)
        _, _, sem_valores = baixar(page)
        assert "VOIL-01" in sem_valores
        assert set(VALOR.findall(sem_valores)) == set(VALOR.findall(texto))
        fechar(page)

        # 9. Muitos ambientes: mais de uma página, numeradas, sem perder nenhum.
        produto = documento(page, "ORC-02")["produtosAcabados"][0]
        mudar_orcamento(page, {"produtosAcabados": [
            {**produto, "id": f"p{n}", "ambiente": f"Suíte {n:02d}", "itens": [{**item, "id": f"p{n}-{item['id']}"} for item in produto["itens"]]}
            for n in range(1, 25)
        ]})
        abrir_envio(page, "#btn-enviar-proposta")
        assert "24 produtos, com a lista completa no PDF." in page.locator("#mensagemCliente").input_value()
        esperar_pdf(page)
        _, leitor, longo = baixar(page)
        total = len(leitor.pages)
        assert total > 1 and f"{total} páginas" in page.locator("#statusPdfCliente").inner_text()
        for n in range(1, 25):
            assert longo.count(f"(Suíte {n:02d})") == 2, n
            # Cada ambiente detalhado fica inteiro em uma página, com título e última peça juntos.
            assert any(re.search(rf"\(Suíte {n:02d}\)\s*Código[\s\S]*?CONF-3", pagina.extract_text()) for pagina in leitor.pages), n
        assert all(f"página {n} de {total}" in pagina.extract_text() for n, pagina in enumerate(leitor.pages, 1))
        fechar(page)

        # 10. Sem celular, o WhatsApp pede o contato; em tela de celular a janela cabe sem rolagem lateral.
        mudar_orcamento(page, {"infoGerais": {"celularCliente": ""}})
        page.set_viewport_size({"width": 390, "height": 844})
        abrir_envio(page, "#btn-enviar-proposta")
        assert "sem celular cadastrado" in page.locator("#destinatarioEnvio").inner_text()
        assert link(page)[0] == "https://wa.me/"
        assert page.evaluate("""() => {
            const janela = document.querySelector('#modalEnviarCliente .modal-content');
            return janela.scrollWidth <= janela.clientWidth + 1
                && document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1;
        }""")
        fechar(page)
        page.set_viewport_size({"width": 1366, "height": 768})

        # 11. Orçamento perdido não é enviado até reabrir a negociação.
        mudar_orcamento(page, {"statusDocumento": "perdido"})
        assert page.locator("#btn-enviar-proposta").is_disabled()
        assert "Reabra" in page.locator("#btn-enviar-proposta").get_attribute("title")

        browser.close()

    assert erros == [], erros
    print("Teste do envio passou: mensagem, link, PDF, compartilhar, falhas e celular validados.")


if __name__ == "__main__":
    main()
