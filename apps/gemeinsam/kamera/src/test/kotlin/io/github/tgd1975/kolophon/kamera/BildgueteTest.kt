package io.github.tgd1975.kolophon.kamera

import org.junit.Assert.assertEquals
import org.junit.Test

class BildgueteTest {
    private val grenzen = Guetegrenzen(zuDunkelUnter = 60.0, unscharfUnter = 100.0)

    private fun bild(wert: (x: Int, y: Int) -> Int) = IntArray(64 * 48) { wert(it % 64, it / 64) }

    @Test
    fun scharfUndHellOhneHinweis() {
        val guete = Bildguete.messe(bild { x, y -> if ((x / 4 + y / 4) % 2 == 0) 40 else 220 }, 64, 48)
        assertEquals(emptyList<Gueteproblem>(), guete.probleme(grenzen))
    }

    @Test
    fun flachUndDunkelGibtBeideHinweise() {
        val guete = Bildguete.messe(bild { _, _ -> 20 }, 64, 48)
        assertEquals(20.0, guete.helligkeit, 0.01)
        assertEquals(listOf(Gueteproblem.ZU_DUNKEL, Gueteproblem.UNSCHARF), guete.probleme(grenzen))
    }

    @Test
    fun weicherVerlaufIstUnscharf() {
        val guete = Bildguete.messe(bild { x, _ -> 80 + x * 2 }, 64, 48)
        assertEquals(listOf(Gueteproblem.UNSCHARF), guete.probleme(grenzen))
    }
}
