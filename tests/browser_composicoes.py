"""Teste de navegador das composições: salvar os itens de uma cortina e lançar outra só com as quantidades.

Usa o mesmo Firebase simulado e o mesmo catálogo do browser_lancamento.py (porta TEST_PORT, padrão 4178).
"""
import json

from browser_lancamento import MOCK, abrir_sistema, documento, esperar_foco, foco, lancar, sync_playwright


def composicoes(page):
    page.evaluate("async () => { window.__fs = await import('https://www.gstatic.com/firebasejs/11.6.1/firebase-firestore.js'); }")
    return page.evaluate("""async () => (await window.__fs.getDocs(window.__fs.collection({}, 'composicoes')))
        .docs.map(item => ({ id: item.id, ...item.data() }))""")


def produtos(page, orcamento_id="ORC-02"):
    return documento(page, orcamento_id)["produtosAcabados"]


def alterar_preco(page, codigo, **dados):
    page.evaluate(f"([codigo, dados]) => {MOCK}.escreverDiretamente('precos', codigo, {{ ...{MOCK}.lerDiretamente('precos', codigo), ...dados }})", [codigo, dados])


def esperar_aviso(page, texto):
    page.wait_for_function("(texto) => document.getElementById('app-notification').textContent.includes(texto)", arg=texto)


def escolher_composicao(page, nome, ambiente):
    page.locator("#composicaoProdutoAcabado").select_option(label=nome)
    esperar_foco(page, "ambienteProdutoAcabado")
    page.keyboard.type(ambiente)
    page.keyboard.press("Enter")
    page.locator("#modalComposicao").wait_for(state="visible")


def linha(page, indice):
    return page.locator(f'.linha-composicao[data-indice="{indice}"]')


def valores(page):
    return page.locator("#linhasComposicao [data-campo]").evaluate_all("campos => campos.map(campo => campo.value)")


def foco_na_linha(page):
    return page.evaluate("""() => {
        const campo = document.activeElement;
        return [Number(campo.closest('.linha-composicao')?.dataset.indice), campo.dataset.campo || campo.id];
    }""")


def main():
    erros = []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)

        # 1. Sem composição salva, a tela de lançamento não muda.
        assert not page.locator("#grupoComposicao").is_visible()

        # 2. O botão avisa enquanto o orçamento é criado e volta ao normal, dando certo ou errado.
        page.evaluate("""() => {
            const botao = document.getElementById('btn-novo-orcamento');
            window.__textos = [];
            new MutationObserver(() => window.__textos.push(botao.textContent)).observe(botao, { childList: true });
        }""")
        original = page.locator("#btn-novo-orcamento").inner_text()
        page.evaluate(f"() => {MOCK}.falharProximaTransacao('unavailable')")
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "btn-novo-orcamento")
        assert page.locator("#btn-novo-orcamento").inner_text() == original
        assert "não foi criado" in page.locator("#sync-status").inner_text()
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        assert page.evaluate("window.__textos") == ["Criando orçamento…", original] * 2, page.evaluate("window.__textos")
        assert page.locator("#sync-status").inner_text() == "Dados sincronizados"

        # 3. Monta uma cortina e salva só os itens, na ordem e com o suporte repetido.
        page.locator("#nomeProdutoAcabado").fill("Wave com forro")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        for termo, quantidade in [("VOIL-01", 7.5), ("FORRO-02", 6.5), ("SUP-2V", 3), ("SUP-2V", 1), ("CONF-3", 2.66)]:
            lancar(page, termo, quantidade)
        page.keyboard.press("Escape")
        page.locator(".btn-salvar-composicao").click()
        page.locator("#modalSalvarComposicao").wait_for(state="visible")
        esperar_foco(page, "nomeComposicao")
        assert page.locator("#nomeComposicao").input_value() == "Wave com forro"
        assert page.locator("#itensSalvarComposicao li").count() == 5
        page.keyboard.press("Enter")
        page.locator("#modalSalvarComposicao").wait_for(state="hidden")
        [salva] = composicoes(page)
        assert salva["nome"] == "Wave com forro"
        assert [item["codigo"] for item in salva["itens"]] == ["VOIL-01", "FORRO-02", "SUP-2V", "SUP-2V", "CONF-3"]
        assert all(set(item) == {"codigo", "descricao"} for item in salva["itens"]), salva
        original_sala = produtos(page)[0]

        # 4. Usar: nome sugerido, quantidades em branco e nada gravado até o fim.
        escolher_composicao(page, "Wave com forro (5 itens)", "Quarto")
        assert page.locator("#tituloComposicao").inner_text() == "Wave com forro – Quarto"
        assert valores(page) == [""] * 5
        assert foco_na_linha(page) == [0, "quantidade"]
        assert len(produtos(page)) == 1

        # 5. Item sem quantidade não entra em silêncio.
        page.keyboard.type("4")
        page.locator("#btn-lancar-composicao").click()
        assert "4 itens sem quantidade" in page.locator("#avisoComposicao").inner_text()
        assert foco_na_linha(page) == [1, "quantidade"]
        assert page.locator(".linha-composicao.com-pendencia").count() == 4
        assert len(produtos(page)) == 1

        # 6. Preenche só com o teclado; o preço alterado no catálogo com a janela aberta vale na gravação.
        for quantidade in ["3.5", "2", "1", "1.8"]:
            page.keyboard.type(quantidade)
            page.keyboard.press("Enter")
        assert foco(page) == "btn-lancar-composicao"
        assert "5 de 5 itens prontos" in page.locator("#totalComposicao").inner_text()
        alterar_preco(page, "VOIL-01", precoCompra=30)
        page.keyboard.press("Enter")
        page.locator("#modalComposicao").wait_for(state="hidden")
        sala, quarto = produtos(page)
        assert sala == original_sala, "usar a composição não pode mexer na cortina de origem"
        assert (quarto["nome"], quarto["ambiente"]) == ("Wave com forro", "Quarto")
        assert [(i["codigo"], i["quantidade"], i["ambiente"]) for i in quarto["itens"]] == [
            ("VOIL-01", 4, "Quarto"), ("FORRO-02", 3.5, "Quarto"), ("SUP-2V", 2, "Quarto"), ("SUP-2V", 1, "Quarto"), ("CONF-3", 1.8, "Quarto"),
        ]
        assert [i["precoTotal"] for i in quarto["itens"]] == [360, 136.5, 64, 32, 594]
        # Mesmo formato de um item lançado peça por peça.
        assert [sorted(i) for i in quarto["itens"]] == [sorted(i) for i in sala["itens"]]
        assert len({i["id"] for p in (sala, quarto) for i in p["itens"]}) == 10
        assert [page.locator(f"#{campo}").input_value() for campo in ("nomeProdutoAcabado", "ambienteProdutoAcabado", "composicaoProdutoAcabado")] == ["", "", ""]
        assert page.locator("#btn-criar-produto-acabado").inner_text() == "Criar Produto Acabado"

        # 7. Produto inativo aparece e bloqueia; trocar o tecido mantém a metragem; tirar remove só daqui.
        alterar_preco(page, "FORRO-02", status="Inativo")
        page.locator("#nomeProdutoAcabado").fill("Cortina da Ana")
        escolher_composicao(page, "Wave com forro (5 itens)", "Escritório")
        assert page.locator("#tituloComposicao").inner_text() == "Cortina da Ana – Escritório", "o nome digitado não pode ser trocado"
        assert "Tergal verão" in linha(page, 1).inner_text() and "não está mais ativo" in linha(page, 1).inner_text()
        for quantidade in ["5", "2", "1", "3"]:
            page.keyboard.type(quantidade)
            page.keyboard.press("Enter")
        assert foco(page) == "trocaComposicao-1"
        page.locator("#btn-lancar-composicao").click()
        assert "1 item fora do catálogo" in page.locator("#avisoComposicao").inner_text()
        assert foco(page) == "trocaComposicao-1" and len(produtos(page)) == 2
        page.keyboard.type("rolo tela")
        page.keyboard.press("Enter")
        assert foco_na_linha(page) == [1, "largura"]
        for medida in ["2", "1.5"]:
            page.keyboard.type(medida)
            page.keyboard.press("Enter")

        linha(page, 0).get_by_role("button", name="Trocar").click()
        assert foco(page) == "trocaComposicao-0"
        page.keyboard.press("Escape")
        assert page.locator("#modalComposicao").is_visible() and foco_na_linha(page) == [0, "quantidade"]
        linha(page, 0).get_by_role("button", name="Trocar").click()
        page.locator("#btn-lancar-composicao").click()
        assert "Escolha o novo produto do item 1" in page.locator("#avisoComposicao").inner_text()
        assert len(produtos(page)) == 2
        page.keyboard.type("voil linho")
        page.keyboard.press("Enter")
        assert linha(page, 0).locator("[data-campo]").input_value() == "5"
        linha(page, 3).get_by_role("button", name="Tirar").click()
        assert page.locator(".linha-composicao").count() == 4

        # 8. Gravação recusada mantém tudo na tela; Enter repetido depois grava uma vez só.
        page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(() => false)")
        page.locator("#btn-lancar-composicao").click()
        page.wait_for_function("document.getElementById('avisoComposicao').textContent.includes('não foi gravada')")
        assert valores(page) == ["5", "2", "1.5", "1", "2", "3"], valores(page)
        assert len(produtos(page)) == 2
        page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(null)")
        page.evaluate("() => { for (let i = 0; i < 3; i++) document.getElementById('btn-lancar-composicao').click(); }")
        page.locator("#modalComposicao").wait_for(state="hidden")
        assert len(produtos(page)) == 3
        assert [(i["codigo"], i["quantidade"], i["largura"], i["altura"]) for i in produtos(page)[2]["itens"]] == [
            ("VOIL-010", 5, None, 3), ("ROLO-1", 1, 2, 1.5), ("SUP-2V", 2, None, None), ("CONF-3", 3, None, 1),
        ]
        assert len(composicoes(page)[0]["itens"]) == 5, "trocar ou tirar vale só para esta cortina"
        alterar_preco(page, "FORRO-02", status="Ativo")

        # 9. Fechar com quantidade digitada pergunta antes; sem nada digitado fecha direto.
        escolher_composicao(page, "Wave com forro (5 itens)", "Varanda")
        page.keyboard.type("9")
        page.once("dialog", lambda dialogo: dialogo.dismiss())
        page.keyboard.press("Escape")
        assert page.locator("#modalComposicao").is_visible() and valores(page)[0] == "9"
        page.once("dialog", lambda dialogo: dialogo.accept())
        page.keyboard.press("Escape")
        page.locator("#modalComposicao").wait_for(state="hidden")
        assert page.locator("#ambienteProdutoAcabado").input_value() == "Varanda"
        page.locator("#btn-criar-produto-acabado").click()
        page.keyboard.press("Escape")
        page.locator("#modalComposicao").wait_for(state="hidden")
        assert len(produtos(page)) == 3

        # Fechar enquanto grava: a cortina entra uma vez, e a próxima janela começa limpa e liberada.
        page.locator("#btn-criar-produto-acabado").click()
        for quantidade in ["1", "1", "1", "1", "1"]:
            page.keyboard.type(quantidade)
            page.keyboard.press("Enter")
        page.evaluate("""() => {
            document.getElementById('btn-lancar-composicao').click();
            document.getElementById('btn-cancelar-composicao').click();
        }""")
        esperar_aviso(page, "Varanda: 5 itens lançados")
        assert not page.locator("#modalComposicao").is_visible()
        assert [p["ambiente"] for p in produtos(page)] == ["Sala", "Quarto", "Escritório", "Varanda"]
        assert page.locator("#ambienteProdutoAcabado").input_value() == ""
        escolher_composicao(page, "Wave com forro (5 itens)", "Lavabo")
        assert valores(page) == [""] * 5
        assert page.locator("#btn-lancar-composicao").is_enabled()
        assert page.locator("#btn-lancar-composicao").inner_text() == "Lançar Cortina"
        page.keyboard.press("Escape")
        page.locator("#modalComposicao").wait_for(state="hidden")

        # 10. Nome repetido, mesmo com outra grafia, avisa e substitui em vez de duplicar.
        page.locator(".btn-salvar-composicao").nth(2).click()
        page.locator("#nomeComposicao").fill("WAVE  com fôrro")
        assert "Já existe a composição" in page.locator("#avisoSalvarComposicao").inner_text()
        page.locator("#btn-salvar-composicao").click()
        page.locator("#modalSalvarComposicao").wait_for(state="hidden")
        [substituida] = composicoes(page)
        assert substituida["id"] == salva["id"] and len(substituida["itens"]) == 4
        page.locator(".btn-salvar-composicao").nth(0).click()
        page.locator("#nomeComposicao").fill("Clássica")
        page.locator("#btn-salvar-composicao").click()
        page.locator("#modalSalvarComposicao").wait_for(state="hidden")
        assert page.locator("#composicaoProdutoAcabado option").all_inner_texts() == [
            "Nenhuma (lançar item por item)", "Clássica (5 itens)", "WAVE com fôrro (4 itens)",
        ]

        # 11. O backup leva as composições; se a leitura delas falhar, nenhum arquivo sai incompleto.
        page.locator("#btn-tab-3").click()
        with page.expect_download() as baixado:
            page.locator("#btn-exportar-dados").click()
        with open(baixado.value.path(), encoding="utf-8") as arquivo:
            backup = json.load(arquivo)
        assert backup["versaoBackup"] == 2
        assert sorted(c["nome"] for c in backup["composicoes"]) == ["Clássica", "WAVE com fôrro"]
        baixados = []
        page.on("download", lambda arquivo: baixados.append(arquivo))
        page.evaluate(f"() => {MOCK}.falharLeituraDe('composicoes')")
        page.locator("#btn-exportar-dados").click()
        esperar_aviso(page, "falha ao ler as composições")
        page.evaluate(f"() => {MOCK}.falharLeituraDe(null)")
        assert baixados == []

        # 12. Gerenciar: renomear, recusar nome repetido e excluir sem tocar nos orçamentos.
        antes = documento(page, "ORC-02")
        page.locator("#btn-abrir-gerenciador-de-composicoes").click()
        segunda = page.locator(".composicao-salva").nth(1)
        segunda.locator("input").fill("classica")
        segunda.get_by_role("button", name="Salvar nome").click()
        esperar_aviso(page, "Já existe a composição")
        segunda.locator("input").fill("Wave leve")
        segunda.get_by_role("button", name="Salvar nome").click()
        esperar_aviso(page, "renomeada")
        assert sorted(c["nome"] for c in composicoes(page)) == ["Clássica", "Wave leve"]
        page.once("dialog", lambda dialogo: dialogo.accept())
        page.locator(".composicao-salva").nth(0).get_by_role("button", name="Excluir").click()
        esperar_aviso(page, "excluída")
        assert [c["nome"] for c in composicoes(page)] == ["Wave leve"]
        assert documento(page, "ORC-02") == antes
        page.keyboard.press("Escape")

        # 13. Orçamento perdido: não lança por composição, mas os itens ainda podem ser salvos.
        page.locator("#btn-tab-1").click()
        page.evaluate(f"() => {MOCK}.escreverDiretamente('orcamentos', 'ORC-02', {{ ...{MOCK}.lerDiretamente('orcamentos', 'ORC-02'), statusDocumento: 'perdido' }})")
        assert page.locator("#btn-criar-produto-acabado").is_disabled()
        assert page.locator(".btn-salvar-composicao").first.is_enabled()
        page.evaluate(f"() => {MOCK}.escreverDiretamente('orcamentos', 'ORC-02', {{ ...{MOCK}.lerDiretamente('orcamentos', 'ORC-02'), statusDocumento: 'orcamento' }})")

        # 14. Celular: a janela cabe na tela, sem rolagem lateral.
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#ambienteProdutoAcabado").fill("")
        page.locator("#nomeProdutoAcabado").fill("")
        escolher_composicao(page, "Wave leve (4 itens)", "Suíte")
        assert page.evaluate("""() => {
            const janela = document.querySelector('#modalComposicao .modal-content');
            return janela.scrollWidth <= janela.clientWidth + 1
                && document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1;
        }""")
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 1366, "height": 768})

        # 15. Composições indisponíveis não derrubam o lançamento, e salvar avisa em vez de duplicar.
        page.evaluate(f"() => {MOCK}.falharListenerDe('composicoes')")
        assert not page.locator("#grupoComposicao").is_visible()
        page.locator(".btn-salvar-composicao").first.click()
        esperar_aviso(page, "não foram carregadas")
        assert not page.locator("#modalSalvarComposicao").is_visible()
        page.locator("#nomeProdutoAcabado").fill("Rolô")
        page.locator("#ambienteProdutoAcabado").fill("Cozinha")
        page.locator("#btn-criar-produto-acabado").click()
        page.locator("#modalAdicionarItem").wait_for(state="visible")

        browser.close()

    assert erros == [], erros
    print("Teste das composições passou: salvar, usar, pendências, troca, substituição, backup e celular validados.")


if __name__ == "__main__":
    main()
