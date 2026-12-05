package com.mattia.calculator.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SecondaryScrollableTabRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mattia.calculator.input.Completion
import com.mattia.calculator.input.Library

/**
 * The library: a floating card (not a new screen) with everything that is awkward to type
 * on a phone keyboard, grouped in tabs like the TI-Nspire catalog. Tapping an item inserts
 * it at the caret. The keyboard stays open because nothing here takes focus.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryPanel(onPick: (Completion) -> Unit, modifier: Modifier = Modifier) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    val colors = MaterialTheme.colorScheme
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(28.dp),
        color = colors.surfaceContainerHigh,
        shadowElevation = 8.dp,
    ) {
        Column {
            SecondaryScrollableTabRow(
                selectedTabIndex = tab,
                containerColor = Color.Transparent,
                // No 90dp minimum / edge padding: all five tabs fit on a phone; narrower screens still scroll.
                edgePadding = 8.dp,
                minTabWidth = 0.dp,
                divider = {},
            ) {
                Library.TABS.forEachIndexed { i, t ->
                    Tab(selected = i == tab, onClick = { tab = i }) {
                        Text(t.title, maxLines = 1, modifier = Modifier.padding(horizontal = 10.dp, vertical = 14.dp))
                    }
                }
            }
            val sections = Library.TABS[tab].sections
            val grid = rememberLazyGridState()
            LaunchedEffect(tab) { grid.scrollToItem(0) }
            LazyVerticalGrid(
                columns = GridCells.Adaptive(52.dp),
                state = grid,
                modifier = Modifier.fillMaxWidth().heightIn(max = 300.dp),
                contentPadding = PaddingValues(start = 12.dp, end = 12.dp, top = 4.dp, bottom = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                sections.forEach { s ->
                    if (sections.size > 1) {
                        item(key = "h:${s.title}", span = { GridItemSpan(maxLineSpan) }) {
                            Text(
                                s.title,
                                style = MaterialTheme.typography.labelMedium,
                                color = colors.onSurfaceVariant,
                                modifier = Modifier.padding(start = 4.dp, top = 8.dp, bottom = 2.dp),
                            )
                        }
                    }
                    items(s.items, key = { "${s.title}:${it.label}" }, span = { GridItemSpan(minOf(s.span, maxLineSpan)) }) { c ->
                        LibraryKey(c, wide = s.span > 1, onClick = { onPick(c) })
                    }
                }
            }
        }
    }
}

@Composable
private fun LibraryKey(c: Completion, wide: Boolean, onClick: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(12.dp),
        color = colors.surfaceContainerHighest,
        modifier = Modifier.height(if (wide) 52.dp else 48.dp),
    ) {
        Column(
            Modifier.padding(horizontal = if (wide) 10.dp else 2.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = if (wide) Alignment.Start else Alignment.CenterHorizontally,
        ) {
            Text(
                if (c.kind == Completion.Kind.Function) "${c.label}( )" else c.label,
                style = if (wide) MaterialTheme.typography.bodyMedium else MaterialTheme.typography.titleMedium,
                fontFamily = if (wide) FontFamily.Monospace else null,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (wide && c.hint.isNotBlank()) {
                Text(
                    c.hint,
                    style = MaterialTheme.typography.labelSmall,
                    color = colors.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}
