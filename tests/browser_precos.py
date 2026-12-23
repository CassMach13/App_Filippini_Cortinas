"""Preço segurado: o cadastro não altera item já orçado, e o reajuste só acontece pelo botão Atualizar Preços."""

from browser_lancamento import MOCK, abrir_sistema, documento, esperar_foco, lancar, sync_playwright


def itens(page, orcamento_id="ORC-02"):
    dados = documento(page, orcamento_id)
    return [item for produto in dados["produtosAcabados"] for item in produto["itens"]] + dados.get("itens", [])


def valores(page, orcamento_id="ORC-02"):
    return [(i["codigo"], i["quantidade"], i["precoUnitario"], i["precoTotal"]) for i in itens(page, orcamento_id)]


def mudar_cadastro(page, codigo, **dados):
    """Outro aparelho altera o produto no cadastro."""
    page.evaluate(
        f"([codigo, dados]) => {MOCK}.escreverDiretamente('precos', codigo, {{ ...{MOCK}.lerDiretamente('precos', codigo), ...dados }})",
        [codigo, dados],
    )


def abrir_edicao(page, indice):
    page.locator('.btn-item-action[data-action="edit"]').nth(indice).click()
    page.locator("#modalEdicaoItem").wait_for(state="visible")


def salvar_edicao(page):
    page.locator("#btn-salvar-edicao-item").click()
    page.locator("#modalEdicaoItem").wait_for(state="hidden")


def abrir_precos(page):
    page.locator("#btn-atualizar-precos").click()
    page.locator("#modalAtualizarPrecos").wait_for(state="visible")


def texto(page, seletor):
    return " ".join(page.locator(seletor).inner_text().replace("\xa0", " ").split())


def main():
    erros = []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)
        page.on("dialog", lambda dialogo: dialogo.accept())
        page.set_default_timeout(10000)

        # 1. Orçamento novo: sem itens não há preço para atualizar.
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        assert page.locator("#btn-atualizar-precos").is_disabled()
        page.locator("#nomeCliente").fill("Cliente Teste")
        page.locator("#nomeProdutoAcabado").fill("Cortina")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        lancar(page, "VOIL-01", 2)
        lancar(page, "FORRO-02", 2)
        lancar(page, "SUP-2V", 3)
        page.keyboard.press("Escape")
        page.locator("#modalAdicionarItem").wait_for(state="hidden")
        orcado = [("VOIL-01", 2, 60, 120), ("FORRO-02", 2, 39, 78), ("SUP-2V", 3, 32, 96)]
        assert valores(page) == orcado, valores(page)

        # 2. Com os preços iguais, a janela avisa e não oferece nada para gravar.
        abrir_precos(page)
        assert "já são os do cadastro" in texto(page, "#resumoAtualizarPrecos")
        assert not page.locator("#btn-aplicar-precos").is_visible()
        assert not page.locator("#totalAtualizarPrecos").is_visible()
        page.keyboard.press("Escape")
        page.locator("#modalAtualizarPrecos").wait_for(state="hidden")

        # 3. O cadastro muda: o orçamento não.
        mudar_cadastro(page, "VOIL-01", precoCompra=30)
        mudar_cadastro(page, "FORRO-02", precoCompra=15)
        assert valores(page) == orcado, valores(page)

        # 4. Editar só a observação mantém todos os valores; a janela mostra o preço orçado e o de hoje.
        antes = itens(page)[0]
        abrir_edicao(page, 0)
        previa = texto(page, "#previewCalculoEdicao")
        assert "Preço Total Previsto: R$ 120,00" in previa, previa
        assert "Preço orçado mantido: R$ 60,00." in previa and "Hoje no cadastro: R$ 90,00" in previa, previa
        page.locator("#edicaoObservacoesItem").fill("barra dupla")
        salvar_edicao(page)
        assert itens(page)[0] == {**antes, "observacoes": "barra dupla"}, itens(page)[0]

        # 5. Mudar a quantidade recalcula pelo preço orçado.
        abrir_edicao(page, 0)
        page.locator("#edicaoQuantidadeItem").fill("2.5")
        assert "Preço Total Previsto: R$ 150,00" in texto(page, "#previewCalculoEdicao")
        salvar_edicao(page)
        assert valores(page)[0] == ("VOIL-01", 2.5, 60, 150), valores(page)[0]
        assert (itens(page)[0]["precoCompraUnitario"], itens(page)[0]["custoReal"]) == (20, 50)

        # 6. Produto inativo ou excluído do cadastro: o item continua editável, com o preço orçado.
        mudar_cadastro(page, "SUP-2V", precoCompra=99, status="Inativo")
        abrir_edicao(page, 2)
        page.locator("#edicaoQuantidadeItem").fill("4")
        salvar_edicao(page)
        assert valores(page)[2] == ("SUP-2V", 4, 32, 128), valores(page)[2]
        page.evaluate(f"() => {MOCK}.excluirDiretamente('precos', 'SUP-2V')")
        abrir_edicao(page, 2)
        page.locator("#edicaoQuantidadeItem").fill("5")
        salvar_edicao(page)
        assert valores(page)[2] == ("SUP-2V", 5, 32, 160), valores(page)[2]

        # 7. Trocar o produto do item usa o preço atual do cadastro.
        abrir_edicao(page, 1)
        page.locator("#edicaoCodigoItem").fill("VOIL-010")
        assert "mantido" not in texto(page, "#previewCalculoEdicao")
        page.locator("#edicaoCodigoItem").fill("CONF-3")
        salvar_edicao(page)
        assert valores(page)[1] == ("CONF-3", 2, 330, 660), valores(page)[1]
        mudar_cadastro(page, "CONF-3", precoCompra=170)

        # 8. A cópia leva os preços orçados, não os de hoje.
        page.locator("#btn-duplicar-orcamento").click()
        page.wait_for_function("document.getElementById('seletorOrcamento').value === 'ORC-03'")
        assert valores(page, "ORC-03") == valores(page, "ORC-02")

        # 9. Atualizar Preços mostra a diferença por item e no total. Manter Preços não grava nada.
        copia = documento(page, "ORC-03")
        abrir_precos(page)
        linhas = page.locator("#itensAtualizarPrecos .linha-preco")
        assert linhas.count() == 2, linhas.count()
        assert "Voil Shantung" in texto(page, "#itensAtualizarPrecos .linha-preco:nth-child(1)")
        assert "R$ 60,00 → R$ 90,00 Total: R$ 150,00 → R$ 225,00 (+R$ 75,00)" in texto(page, "#itensAtualizarPrecos .linha-preco:nth-child(1)")
        assert "R$ 330,00 → R$ 340,00 Total: R$ 660,00 → R$ 680,00 (+R$ 20,00)" in texto(page, "#itensAtualizarPrecos .linha-preco:nth-child(2)")
        assert "(SUP-2V): não está mais no cadastro" in texto(page, "#semPrecoAtualizarPrecos")
        assert texto(page, "#totalAtualizarPrecos") == "Total do orçamento: R$ 970,00 → R$ 1.065,00 (+R$ 95,00)", texto(page, "#totalAtualizarPrecos")
        page.locator("#btn-cancelar-atualizar-precos").click()
        page.locator("#modalAtualizarPrecos").wait_for(state="hidden")
        assert documento(page, "ORC-03") == copia

        # 10. Marcar e desmarcar muda o total e o botão; sem nenhum item, não há o que gravar.
        abrir_precos(page)
        page.locator("#marcarTodosPrecos").uncheck()
        assert page.locator("#btn-aplicar-precos").is_disabled()
        assert "(R$ 0,00)" in texto(page, "#totalAtualizarPrecos")
        page.locator("#itensAtualizarPrecos input").first.check()
        assert texto(page, "#btn-aplicar-precos") == "Atualizar 1 Item"
        assert "R$ 970,00 → R$ 1.045,00" in texto(page, "#totalAtualizarPrecos")
        assert page.evaluate("document.activeElement.dataset.chave === document.querySelector('#itensAtualizarPrecos input').dataset.chave")

        # 11. O cadastro muda com a janela aberta: a tela acompanha e grava exatamente o que mostra.
        mudar_cadastro(page, "VOIL-01", precoCompra=32)
        page.wait_for_function("document.getElementById('itensAtualizarPrecos').innerText.includes('96,00')")
        assert "R$ 970,00 → R$ 1.060,00" in texto(page, "#totalAtualizarPrecos")
        assert page.locator("#itensAtualizarPrecos input:checked").count() == 1
        page.locator("#btn-aplicar-precos").click()
        page.locator("#modalAtualizarPrecos").wait_for(state="hidden")
        assert valores(page, "ORC-03") == [("VOIL-01", 2.5, 96, 240), ("CONF-3", 2, 330, 660), ("SUP-2V", 5, 32, 160)], valores(page, "ORC-03")
        assert itens(page, "ORC-03")[0]["precoCompraUnitario"] == 32
        assert itens(page, "ORC-03")[0]["observacoes"] == "barra dupla"
        assert valores(page, "ORC-02")[0] == ("VOIL-01", 2.5, 60, 150), "o outro orçamento não muda"
        assert "Preço de 1 item atualizado" in texto(page, "#app-notification")

        # 12. Gravação recusada: nada muda e a janela continua aberta para tentar de novo.
        gravado = documento(page, "ORC-03")
        abrir_precos(page)
        page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(() => false)")
        page.locator("#btn-aplicar-precos").click()
        page.wait_for_function("document.getElementById('avisoAtualizarPrecos').textContent !== ''")
        assert documento(page, "ORC-03") == gravado
        assert page.locator("#itensAtualizarPrecos .linha-preco").count() == 1
        assert texto(page, "#btn-aplicar-precos") == "Atualizar 1 Item"
        page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(null)")

        # Conexão lenta: a janela pode ser fechada durante a gravação, que termina normalmente.
        page.evaluate(f"() => {MOCK}.definirAtrasoDeEscrita(600)")
        page.locator("#btn-aplicar-precos").click()
        assert texto(page, "#btn-aplicar-precos") == "Atualizando…" and page.locator("#btn-aplicar-precos").is_disabled()
        page.keyboard.press("Escape")
        page.locator("#modalAtualizarPrecos").wait_for(state="hidden")
        page.wait_for_function(f"{MOCK}.lerDiretamente('orcamentos', 'ORC-03').produtosAcabados[0].itens[1].precoUnitario === 340")
        page.evaluate(f"() => {MOCK}.definirAtrasoDeEscrita(0)")
        page.wait_for_timeout(300)
        gravado = documento(page, "ORC-03")
        mudar_cadastro(page, "CONF-3", precoCompra=180)
        abrir_precos(page)

        # 13. Outro aparelho fecha o pedido com a janela aberta: ela fecha sem gravar, e o botão trava.
        page.evaluate(
            f"(dados) => {MOCK}.escreverDiretamente('orcamentos', 'ORC-03', dados)",
            {**gravado, "statusDocumento": "perdido"},
        )
        page.locator("#modalAtualizarPrecos").wait_for(state="hidden")
        assert page.locator("#btn-atualizar-precos").is_disabled()
        assert "Reabra" in page.locator("#btn-atualizar-precos").get_attribute("title")
        assert valores(page, "ORC-03") == [(i["codigo"], i["quantidade"], i["precoUnitario"], i["precoTotal"]) for i in gravado["produtosAcabados"][0]["itens"]]

        # 14. Pedido confirmado mantém os preços da venda.
        page.locator("#seletorOrcamento").select_option("ORC-02")
        page.wait_for_function("!document.getElementById('btn-atualizar-precos').disabled")
        page.locator("#btn-confirmar-pedido").click()
        page.wait_for_function("document.getElementById('btn-atualizar-precos').disabled")
        assert "mantêm os preços da venda" in page.locator("#btn-atualizar-precos").get_attribute("title")
        assert valores(page, "ORC-02")[0] == ("VOIL-01", 2.5, 60, 150)

        # 15. Item no formato antigo, com a comissão embutida: editar o texto não toca em nenhum valor, e a
        # quantidade nova parte do preço sem comissão recuperado do próprio item (60, e não os 32 × 3 de hoje).
        antigo = {
            "id": "antigo", "ambiente": "Sala", "codigo": "VOIL-01", "descricao": "Voil antigo", "cor": "Branco", "categoria": "Tecido",
            "fornecedor": "Fornecedor Teste", "unidadeMedida": "Metro Linear", "quantidade": 2, "largura": None, "altura": 3,
            "quantidadeCompra": 2, "precoCompraUnitario": 20, "custoReal": 40, "precoUnitario": 66, "precoTotal": 132.01,
            "valorComissao": 12, "margemLiquida": 80, "margemPercentual": 60, "observacoes": "",
        }
        page.evaluate(f"(dados) => {MOCK}.escreverDiretamente('orcamentos', 'ORC-50', dados)", {
            **gravado, "id": "ORC-50", "infoGerais": {"nomeCliente": "Antigo"}, "infoComercial": {"percentualComissao": 10},
            "statusDocumento": "orcamento", "produtosAcabados": [], "itens": [antigo],
        })
        page.locator("#seletorOrcamento").select_option("ORC-50")
        page.locator('#tabelaOrcamento tr[data-produto-id="avulsos"]').click()
        abrir_edicao(page, 0)
        assert "R$ 132,01" in texto(page, "#previewCalculoEdicao"), texto(page, "#previewCalculoEdicao")
        page.locator("#edicaoObservacoesItem").fill("texto novo")
        salvar_edicao(page)
        assert itens(page, "ORC-50")[0] == {**antigo, "observacoes": "texto novo"}, itens(page, "ORC-50")[0]
        abrir_edicao(page, 0)
        page.locator("#edicaoQuantidadeItem").fill("4")
        salvar_edicao(page)
        assert valores(page, "ORC-50") == [("VOIL-01", 4, 66, 264)], valores(page, "ORC-50")
        assert not {"valorComissao", "margemLiquida", "margemPercentual"} & set(itens(page, "ORC-50")[0])

        assert not erros, erros
        browser.close()
    print("OK: preço segurado e Atualizar Preços")


if __name__ == "__main__":
    main()
