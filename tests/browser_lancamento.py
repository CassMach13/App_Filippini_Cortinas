"""Teste de navegador do lançamento de orçamento: novo orçamento, peças em sequência, busca e layout.

Usa o mesmo Firebase simulado do browser_smoke.py e um servidor na porta TEST_PORT (padrão 4178).
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIREBASE_MOCKS = PROJECT_ROOT / "tests" / "mocks"
sys.path.insert(0, str(PROJECT_ROOT / ".testdeps"))

from playwright.sync_api import sync_playwright

URL = f"http://127.0.0.1:{os.environ.get('TEST_PORT', '4178')}"
MOCK = "globalThis.__firestoreMock"

# Catálogo fictício com a estrutura de uma cortina wave.
CATALOGO = [
    ("VOIL-010", "Voil linho larg. 3,00m", "Tecido", "Metro Linear", 26, 3, "Linho", 3),
    ("VOIL-01", "Voil Shantung larg. 3,00m", "Tecido", "Metro Linear", 20, 3, "Branco", 3),
    ("FORRO-02", "Tergal verão larg. 3,00m", "Forro", "Metro Linear", 13, 3, "Off White", 3),
    ("SUP-2V", "Suporte curvo para 2 varões", "Acessórios", "Unidade", 16, 2, "Fumê", None),
    ("CONF-3", "Confecção com forro por ml do vão", "Confecção", "Metro Linear", 165, 2, "-", 1),
    ("ROLO-1", "Rolô tela solar", "Persiana", "Metro Quadrado", 180, 2, "Bege", None),
]


def documento(page, orcamento_id):
    return page.evaluate(f"(id) => {MOCK}.lerDiretamente('orcamentos', id)", orcamento_id)


def foco(page):
    return page.evaluate("document.activeElement?.id || ''")


def esperar_foco(page, elemento_id):
    page.wait_for_function("(id) => document.activeElement?.id === id", arg=elemento_id)


def codigos_sugeridos(page):
    return page.locator("#codigoOrcamento-opcoes [role=option]").evaluate_all(
        "itens => itens.map(item => item.dataset.codigo)"
    )


def lancar(page, termo, quantidade):
    """Só com o teclado: busca, Enter escolhe, digita a quantidade, Enter grava e volta para a busca."""
    esperar_foco(page, "codigoOrcamento")
    page.keyboard.type(termo)
    page.keyboard.press("Enter")
    esperar_foco(page, "quantidade")
    assert not page.locator("#codigoOrcamento-opcoes").is_visible(), "a lista não pode reabrir após escolher"
    page.keyboard.type(str(quantidade))
    page.keyboard.press("Enter")
    page.wait_for_function("document.getElementById('codigoOrcamento').value === ''")


def abrir_sistema(playwright, erros):
    """Abre o sistema com o Firebase simulado, entra e carrega o catálogo fictício."""
    browser = playwright.chromium.launch(
        headless=True,
        executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        args=["--no-sandbox"],
    )
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.route(
        "https://www.gstatic.com/firebasejs/11.6.1/firebase-*.js",
        lambda route, request: route.fulfill(
            path=str(FIREBASE_MOCKS / request.url.rsplit("/", 1)[-1]),
            content_type="text/javascript; charset=utf-8",
            headers={"Access-Control-Allow-Origin": "*"},
        ),
    )
    page.route("https://cdnjs.cloudflare.com/**", lambda route: route.fulfill(body="", content_type="text/javascript"))
    page.route("https://fonts.googleapis.com/**", lambda route: route.fulfill(body="", content_type="text/css"))
    page.on("pageerror", lambda erro: erros.append(str(erro)))
    page.goto(URL, wait_until="domcontentloaded")

    page.locator("#login-email").fill("teste@example.com")
    page.locator("#login-password").fill("senha-valida")
    page.locator("#login-password").press("Enter")
    page.locator("#app-container").wait_for(state="visible")
    for codigo, descricao, categoria, unidade, custo, markup, cor, altura in CATALOGO:
        page.evaluate(f"(p) => {MOCK}.escreverDiretamente('precos', p.codigo, p)", {
            "codigo": codigo, "descricao": descricao, "fornecedor": "Fornecedor Teste", "categoria": categoria,
            "unidadeMedida": unidade, "precoCompra": custo, "markup": markup, "cor": cor, "status": "Ativo",
            **({"alturaPadrao": altura} if altura else {}),
        })
    return browser, page


def main():
    erros = []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)

        # 1. Tela inicial: lançamento aberto e dados secundários recolhidos, com resumo do que existe.
        assert page.locator("#tab2").is_visible()
        assert page.locator("#maisDadosOrcamento").get_attribute("open") is None
        assert "Validade 15/01/2025" in page.locator("#resumoMaisDados").inner_text()

        # 2. Falha ao criar mantém o orçamento atual e libera a tela.
        antigo = documento(page, "ORC-01")
        page.evaluate(f"() => {MOCK}.falharProximaTransacao('unavailable')")
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "btn-novo-orcamento")
        assert page.locator("#orcamentoId").inner_text() == "ORC-01"
        assert page.evaluate("document.getElementById('tab2').inert") is False

        # 3. Novo orçamento abre o novo, já no nome do cliente. O cliente antigo não é tocado.
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        assert page.locator("#orcamentoId").inner_text() == "ORC-02"
        assert page.locator("#seletorOrcamento").input_value() == "ORC-02"
        page.keyboard.type("Cliente Novo")
        page.keyboard.press("Tab")
        page.wait_for_function(f"() => {MOCK}.lerDiretamente('orcamentos', 'ORC-02').infoGerais.nomeCliente === 'Cliente Novo'")
        assert documento(page, "ORC-01") == antigo
        assert "Sem validade" in page.locator("#resumoMaisDados").inner_text()

        # 4. Criar o produto acabado por Enter abre a janela de peças com o cursor na busca.
        page.locator("#nomeProdutoAcabado").fill("Cortina Wave")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        page.locator("#modalAdicionarItem").wait_for(state="visible")
        esperar_foco(page, "codigoOrcamento")

        # 5. Busca: palavras em qualquer ordem, sem acento, e código idêntico em primeiro lugar.
        busca = page.locator("#codigoOrcamento")
        for termo, esperado in [("branco voil", ["VOIL-01"]), ("confeccao", ["CONF-3"]), ("VOIL-01", ["VOIL-01", "VOIL-010"])]:
            busca.fill(termo)
            assert codigos_sugeridos(page) == esperado, (termo, codigos_sugeridos(page))
        busca.fill("")

        # 6. Peças em sequência, só com o teclado, sem fechar a janela.
        for termo, quantidade in [("voil branco", 7.5), ("tergal verao", 6.5), ("SUP-2V", 3), ("confeccao", 2.66)]:
            lancar(page, termo, quantidade)
        assert page.locator("#modalAdicionarItem").is_visible()
        assert "4 itens lançados. Último: CONF-3" in page.locator("#itensLancadosNaJanela").inner_text()
        itens = documento(page, "ORC-02")["produtosAcabados"][0]["itens"]
        assert [(i["codigo"], i["quantidade"], i["ambiente"]) for i in itens] == [
            ("VOIL-01", 7.5, "Sala"), ("FORRO-02", 6.5, "Sala"), ("SUP-2V", 3, "Sala"), ("CONF-3", 2.66, "Sala"),
        ]
        assert [i["precoTotal"] for i in itens] == [450, 253.5, 96, 877.8]

        # 7. Persiana por m²: a escolha leva à largura, Enter passa à altura e grava.
        page.keyboard.type("rolo tela")
        page.keyboard.press("Enter")
        esperar_foco(page, "largura")
        page.keyboard.type("2")
        page.keyboard.press("Enter")
        esperar_foco(page, "altura")
        page.keyboard.type("1.5")
        page.keyboard.press("Enter")
        page.wait_for_function("document.getElementById('itensLancadosNaJanela').textContent.includes('5 itens')")
        assert not page.locator("#largura").is_visible(), "as medidas da peça anterior não podem ficar na tela"
        rolo = documento(page, "ORC-02")["produtosAcabados"][0]["itens"][4]
        assert (rolo["largura"], rolo["altura"], rolo["precoTotal"]) == (2, 1.5, 1080)

        # 8. Enter repetido durante a gravação não lança a peça duas vezes.
        busca.fill("SUP-2V")
        busca.press("Enter")
        page.evaluate("""() => {
            const quantidade = document.getElementById('quantidade');
            for (let i = 0; i < 3; i++) {
                quantidade.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
            }
        }""")
        page.wait_for_function("document.getElementById('itensLancadosNaJanela').textContent.includes('6 itens')")
        assert len(documento(page, "ORC-02")["produtosAcabados"][0]["itens"]) == 6

        # 9. Gravação recusada: a peça continua preenchida e nada é gravado; tentar de novo grava uma vez.
        busca.fill("SUP-2V")
        busca.press("Enter")
        page.locator("#quantidade").fill("9")
        page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(() => false)")
        page.locator("#btn-adicionar-item-continuar").click()
        page.wait_for_function("document.getElementById('app-notification').textContent.includes('Não foi possível salvar')")
        assert page.locator("#modalAdicionarItem").is_visible()
        assert (busca.input_value(), page.locator("#quantidade").input_value()) == ("SUP-2V", "9")
        assert len(documento(page, "ORC-02")["produtosAcabados"][0]["itens"]) == 6
        page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(null)")
        page.locator("#btn-adicionar-item").click()
        page.locator("#modalAdicionarItem").wait_for(state="hidden")
        assert [i["quantidade"] for i in documento(page, "ORC-02")["produtosAcabados"][0]["itens"]][-1] == 9
        assert len(documento(page, "ORC-02")["produtosAcabados"][0]["itens"]) == 7

        # 10. Com dois produtos, a lista em uso continua aberta a cada gravação e fechar é respeitado.
        page.locator("#nomeProdutoAcabado").fill("Cortina Wave")
        page.locator("#ambienteProdutoAcabado").fill("Quarto")
        page.locator("#btn-criar-produto-acabado").click()
        page.locator("#modalAdicionarItem").wait_for(state="visible")
        lancar(page, "voil branco", 5)
        page.keyboard.press("Escape")
        page.locator("#modalAdicionarItem").wait_for(state="hidden")
        sala, quarto = [p["id"] for p in documento(page, "ORC-02")["produtosAcabados"]]
        linhas = lambda produto_id: page.locator(f".componente-row-{produto_id}:not(.hidden-row)").count()
        assert (linhas(sala), linhas(quarto)) == (8, 2)
        page.locator(f'tr[data-produto-id="{sala}"]').click(position={"x": 60, "y": 10})
        assert linhas(sala) == 0
        page.locator(f'.btn-add-item-to-produto[data-produto-id="{quarto}"]').click()
        lancar(page, "SUP-2V", 2)
        assert (linhas(sala), linhas(quarto)) == (0, 3)

        # 11. Fechar enquanto grava: a peça entra uma vez e a janela reaberta começa limpa e liberada.
        busca.fill("SUP-2V")
        busca.press("Enter")
        page.evaluate("""() => {
            document.getElementById('btn-adicionar-item-continuar').click();
            document.getElementById('btn-cancelar-adicionar-item').click();
        }""")
        page.wait_for_function("document.getElementById('app-notification').textContent.includes('Item adicionado')")
        assert not page.locator("#modalAdicionarItem").is_visible()
        assert len(documento(page, "ORC-02")["produtosAcabados"][1]["itens"]) == 3
        page.locator(f'.btn-add-item-to-produto[data-produto-id="{quarto}"]').click()
        assert page.locator("#btn-adicionar-item-continuar").is_enabled()
        assert busca.input_value() == "" and page.locator("#itensLancadosNaJanela").inner_text() == ""
        page.keyboard.press("Escape")

        # Computador lento: o que se digita logo ao abrir a janela cai na busca, e o cursor não volta depois.
        page.evaluate("""() => {
            window.__quadroOriginal = window.requestAnimationFrame;
            window.requestAnimationFrame = funcao => setTimeout(() => { funcao(); window.__quadroAtrasado = true; }, 400);
        }""")
        page.locator(f'.btn-add-item-to-produto[data-produto-id="{quarto}"]').click()
        page.keyboard.type("SUP-2V")
        assert busca.input_value() == "SUP-2V", "o texto digitado ao abrir a janela se perdeu"
        page.keyboard.press("Enter")
        page.wait_for_function("window.__quadroAtrasado === true")
        assert foco(page) == "quantidade"
        page.evaluate("() => { window.requestAnimationFrame = window.__quadroOriginal; }")
        page.keyboard.press("Escape")

        # 12. Item avulso em sequência mantém o ambiente digitado.
        page.locator("#btn-adicionar-item-avulso").click()
        page.locator("#ambiente").fill("Varanda")
        busca.focus()
        lancar(page, "SUP-2V", 1)
        assert page.locator("#ambiente").input_value() == "Varanda"
        lancar(page, "SUP-2V", 2)
        page.keyboard.press("Escape")
        assert [(i["ambiente"], i["quantidade"]) for i in documento(page, "ORC-02")["itens"]] == [("Varanda", 1), ("Varanda", 2)]

        # 13. Lista de orçamentos do mais recente para o mais antigo, em ordem numérica.
        page.evaluate(f"""() => ['ORC-100', 'ORC-11'].forEach(id => {MOCK}.escreverDiretamente(
            'orcamentos', id, {{ ...{MOCK}.lerDiretamente('orcamentos', 'ORC-02'), id }}))""")
        ordem = page.locator("#seletorOrcamento option").evaluate_all("opcoes => opcoes.map(opcao => opcao.value)")
        assert ordem == ["ORC-100", "ORC-11", "ORC-02", "ORC-01"], ordem
        assert page.locator("#orcamentoId").inner_text() == "ORC-02"

        # 14. O resumo mostra a comissão mesmo com o bloco recolhido.
        page.locator("#maisDadosOrcamento > summary").click()
        page.once("dialog", lambda dialogo: dialogo.accept())
        page.locator("#vendaComComissao").check()
        page.wait_for_function("document.getElementById('resumoMaisDados').textContent.includes('Comissão 10,00%')")
        page.locator("#maisDadosOrcamento > summary").click()

        # 15. A lista de preços usa a mesma busca.
        page.locator("#btn-tab-0").click()
        page.locator("#buscaProdutos").fill("confeccao vao")
        assert page.locator("#tabelaPrecos tr").count() == 1
        page.locator("#btn-tab-1").click()

        # 16. Celular: sem rolagem lateral da página.
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")

        browser.close()

    assert erros == [], erros
    print("Teste do lançamento passou: novo orçamento, peças em sequência, busca, lista aberta e layout validados.")


if __name__ == "__main__":
    main()
