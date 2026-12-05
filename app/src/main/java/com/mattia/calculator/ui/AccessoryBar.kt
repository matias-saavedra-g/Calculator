package com.mattia.calculator.ui

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconToggleButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import com.mattia.calculator.R

/**
 * The strip that sits right on top of the system keyboard:
 *   [⇤⇥ Tab] [library]            [↑] [↓] [history search]
 * Tab accepts the gray "ghost" suggestion (history line or completion), as in fish.
 * The library button opens the catalog pop-up (LibraryPanel) above the input.
 */
@Composable
fun AccessoryBar(
    canAccept: Boolean,
    libraryOpen: Boolean,
    onTab: () -> Unit,
    onLibrary: (Boolean) -> Unit,
    onPrev: () -> Unit,
    onNext: () -> Unit,
    onSearch: () -> Unit,
) {
    Surface(color = MaterialTheme.colorScheme.surfaceContainer) {
        Row(
            Modifier.fillMaxWidth().height(56.dp).padding(horizontal = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FilledTonalIconButton(onClick = onTab, enabled = canAccept) {
                Icon(painterResource(R.drawable.ic_tab), contentDescription = "Accept suggestion (Tab)")
            }
            Spacer(Modifier.width(4.dp))
            IconToggleButton(checked = libraryOpen, onCheckedChange = onLibrary) {
                Icon(painterResource(R.drawable.ic_library), contentDescription = "Library: symbols, functions, commands")
            }
            Spacer(Modifier.weight(1f))
            IconButton(onClick = onPrev) { Icon(painterResource(R.drawable.ic_arrow_up), contentDescription = "Older history (↑)") }
            IconButton(onClick = onNext) { Icon(painterResource(R.drawable.ic_arrow_down), contentDescription = "Newer history (↓)") }
            IconButton(onClick = onSearch) { Icon(painterResource(R.drawable.ic_search), contentDescription = "Fuzzy search history (Ctrl+R)") }
        }
    }
}
