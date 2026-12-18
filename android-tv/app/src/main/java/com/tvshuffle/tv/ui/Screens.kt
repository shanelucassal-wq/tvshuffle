package com.tvshuffle.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.tv.material3.Button
import androidx.tv.material3.Card
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import com.tvshuffle.tv.R
import com.tvshuffle.tv.data.Me
import com.tvshuffle.tv.data.Profile

@Composable
fun App(vm: AppViewModel) {
    val screen by vm.screen.collectAsStateWithLifecycle()
    Box(
        Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).padding(horizontal = 58.dp, vertical = 32.dp)
    ) {
        when (val s = screen) {
            Screen.Loading -> Centered { Text("Loading…") }
            is Screen.ServerSetup -> ServerSetupScreen(s, vm::submitServer)
            is Screen.Pairing -> PairingScreen(s, vm::changeServer)
            is Screen.ProfilePicker -> ProfilePickerScreen(s.me, s.error) { vm.chooseProfile(s.me, it) }
            is Screen.PinEntry -> PinScreen(s) { vm.submitPin(s.me, s.profile, it) }
            is Screen.Home -> HomeScreen(s, onSwitchProfile = { vm.switchProfile(s.me) })
        }
    }
}

@Composable
private fun Centered(content: @Composable () -> Unit) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { content() }
}

@Composable
private fun Header() {
    Column {
        Text(stringResource(R.string.brand_name), style = MaterialTheme.typography.displaySmall, color = MaterialTheme.colorScheme.onBackground)
        Text(stringResource(R.string.brand_tagline), style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.secondary)
    }
}

@Composable
private fun TvTextField(value: String, onChange: (String) -> Unit, password: Boolean = false, modifier: Modifier = Modifier) {
    BasicTextField(
        value = value,
        onValueChange = onChange,
        singleLine = true,
        textStyle = TextStyle(color = MaterialTheme.colorScheme.onSurface, fontSize = 24.sp),
        cursorBrush = SolidColor(MaterialTheme.colorScheme.secondary),
        visualTransformation = if (password) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
        keyboardOptions = if (password) KeyboardOptions(keyboardType = KeyboardType.NumberPassword) else KeyboardOptions(keyboardType = KeyboardType.Uri),
        modifier = modifier
            .width(520.dp)
            .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(10.dp))
            .border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(10.dp))
            .padding(16.dp),
    )
}

@Composable
private fun ErrorText(error: String?) {
    if (error != null) Text(error, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 12.dp))
}

@Composable
fun ServerSetupScreen(s: Screen.ServerSetup, onSubmit: (String) -> Unit) {
    var url by remember(s) { mutableStateOf(s.suggested) }
    val focus = remember { FocusRequester() }
    Column {
        Header()
        Spacer(Modifier.height(40.dp))
        Text("Connect to your TVShuffle server", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.onBackground)
        Text("Enter the address shown when you start the server on your PC, for example 192.168.1.100:8000.",
            color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f), modifier = Modifier.padding(vertical = 12.dp))
        TvTextField(url, { url = it }, modifier = Modifier.focusRequester(focus))
        ErrorText(s.error)
        Spacer(Modifier.height(20.dp))
        Button(onClick = { onSubmit(url) }) { Text("Connect") }
    }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
}

@Composable
fun PairingScreen(s: Screen.Pairing, onChangeServer: () -> Unit) {
    Column {
        Header()
        Spacer(Modifier.height(40.dp))
        Text("Pair this TV", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.onBackground)
        Text("On your phone or computer, open ${s.serverUrl}/admin and enter this code:",
            color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f), modifier = Modifier.padding(vertical = 12.dp))
        Text(s.code.chunked(3).joinToString(" "), fontSize = 72.sp, fontWeight = FontWeight.Bold, letterSpacing = 8.sp,
            color = MaterialTheme.colorScheme.secondary)
        Text("Waiting for approval…", color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.6f))
        ErrorText(s.error)
        Spacer(Modifier.height(28.dp))
        Button(onClick = onChangeServer) { Text("Change server") }
    }
}

@Composable
fun ProfilePickerScreen(me: Me, error: String?, onPick: (Profile) -> Unit) {
    val first = remember { FocusRequester() }
    Column {
        Header()
        Spacer(Modifier.height(40.dp))
        Text("Who's watching?", style = MaterialTheme.typography.headlineMedium, color = MaterialTheme.colorScheme.onBackground)
        Spacer(Modifier.height(24.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
            items(me.profiles, key = { it.id }) { p ->
                val mod = if (p == me.profiles.first()) Modifier.focusRequester(first) else Modifier
                Card(onClick = { onPick(p) }, modifier = mod.size(width = 200.dp, height = 160.dp)) {
                    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(p.name.take(1).uppercase(), fontSize = 48.sp, fontWeight = FontWeight.Bold)
                        Text(p.name + if (p.hasPin) "  🔒" else "", style = MaterialTheme.typography.titleMedium)
                        if (p.isKids) Text("Kids", style = MaterialTheme.typography.labelMedium)
                    }
                }
            }
        }
        ErrorText(error)
    }
    LaunchedEffect(Unit) { runCatching { first.requestFocus() } }
}

@Composable
fun PinScreen(s: Screen.PinEntry, onSubmit: (String) -> Unit) {
    var pin by remember(s) { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    Column {
        Header()
        Spacer(Modifier.height(40.dp))
        Text("Enter PIN for ${s.profile.name}", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.onBackground)
        Spacer(Modifier.height(16.dp))
        TvTextField(pin, { if (it.length <= 4 && it.all(Char::isDigit)) pin = it }, password = true, modifier = Modifier.focusRequester(focus))
        ErrorText(s.error)
        Spacer(Modifier.height(20.dp))
        Button(onClick = { onSubmit(pin) }, enabled = pin.length == 4) { Text("Unlock") }
    }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
}

@Composable
fun HomeScreen(s: Screen.Home, onSwitchProfile: () -> Unit) {
    val nav = listOf("Home", "My Channels", "My Shows", "Franchises", "YouTube", "Schedule", "History", "Settings")
    val first = remember { FocusRequester() }
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Header()
            Spacer(Modifier.width(48.dp))
            Button(onClick = onSwitchProfile) { Text(s.profile.name) }
        }
        Spacer(Modifier.height(24.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            items(nav) { label ->
                val mod = if (label == nav.first()) Modifier.focusRequester(first) else Modifier
                Button(onClick = {}, modifier = mod) { Text(label) }
            }
        }
        Spacer(Modifier.height(36.dp))
        Text("Connected as ${s.me.device.name ?: "this TV"}", style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onBackground)
        Text("Your channels, shows and schedule arrive in the next phase. This screen confirms pairing and profiles work.",
            color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f), modifier = Modifier.padding(top = 8.dp))
    }
    LaunchedEffect(Unit) { runCatching { first.requestFocus() } }
}
