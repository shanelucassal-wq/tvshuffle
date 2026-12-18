package com.tvshuffle.tv.ui

import android.app.Application
import android.os.Build
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.tvshuffle.tv.BuildConfig
import com.tvshuffle.tv.data.ApiException
import com.tvshuffle.tv.data.ServerAddress
import com.tvshuffle.tv.data.Me
import com.tvshuffle.tv.data.PairStartRequest
import com.tvshuffle.tv.data.Profile
import com.tvshuffle.tv.data.SettingsStore
import com.tvshuffle.tv.data.TvShuffleApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

sealed interface Screen {
    data object Loading : Screen
    data class ServerSetup(val suggested: String, val error: String? = null) : Screen
    data class Pairing(val code: String, val serverUrl: String, val error: String? = null) : Screen
    data class ProfilePicker(val me: Me, val error: String? = null) : Screen
    data class PinEntry(val me: Me, val profile: Profile, val error: String? = null) : Screen
    data class Home(val me: Me, val profile: Profile) : Screen
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val store = SettingsStore(app)
    private val _screen = MutableStateFlow<Screen>(Screen.Loading)
    val screen: StateFlow<Screen> = _screen
    private var pollJob: Job? = null
    var main: MainController? = null
        private set
    private var serverUrl: String = ""

    init { viewModelScope.launch { restore() } }

    private suspend fun restore() {
        val s = store.load()
        serverUrl = s.serverUrl.orEmpty()
        if (s.serverUrl == null) { _screen.value = Screen.ServerSetup(DEFAULT_SERVER); return }
        if (s.deviceToken == null) { startPairing(s.serverUrl); return }
        loadMe(s.deviceToken, s.profileId)
    }

    fun submitServer(url: String) {
        val normalized = ServerAddress.normalize(url)
        viewModelScope.launch {
            try {
                TvShuffleApi(normalized).branding() // reachability check
                serverUrl = normalized
                store.saveServer(normalized)
                startPairing(normalized)
            } catch (e: Exception) {
                _screen.value = Screen.ServerSetup(url, "Can't reach $normalized. Check the address and that the TVShuffle server is running.")
            }
        }
    }

    private suspend fun startPairing(url: String) {
        try {
            val api = TvShuffleApi(url)
            val start = api.startPairing(
                PairStartRequest(platform = "android_tv", model = "${Build.MANUFACTURER} ${Build.MODEL}",
                    osVersion = "Android ${Build.VERSION.RELEASE}", appVersion = BuildConfig.VERSION_NAME)
            )
            _screen.value = Screen.Pairing(start.code, url)
            pollJob?.cancel()
            pollJob = viewModelScope.launch {
                while (true) {
                    delay(start.pollIntervalS * 1000L)
                    val r = runCatching { api.pollPairing(start.pairingId, start.pollSecret) }.getOrNull() ?: continue
                    when (r.status) {
                        "approved" -> { store.saveToken(r.deviceToken!!); loadMe(r.deviceToken, null); return@launch }
                        "expired", "consumed" -> { startPairing(url); return@launch }
                    }
                }
            }
        } catch (e: Exception) {
            _screen.value = Screen.ServerSetup(url, "Pairing failed: ${e.message}")
        }
    }

    private var token: String? = null

    private fun goHome(me: Me, profile: Profile) {
        main = MainController(TvShuffleApi(serverUrl, token, profile.id), viewModelScope, "android_tv",
            getApplication<Application>().getSharedPreferences("player", android.content.Context.MODE_PRIVATE))
        _screen.value = Screen.Home(me, profile)
        pendingContinue?.let { (ch, sess) -> pendingContinue = null; main?.autoContinue(getApplication(), ch, sess) }
    }

    private var pendingContinue: Pair<String, String?>? = null

    /** TVShuffle Auto: Autopilot brought the app back because a show ended. */
    fun autoContinue(channelId: String, finishedSession: String?) {
        val m = main
        if (m != null && _screen.value is Screen.Home) m.autoContinue(getApplication(), channelId, finishedSession)
        else pendingContinue = channelId to finishedSession
    }

    fun onResume() {
        main?.let { if (_screen.value is Screen.Home) it.refresh() }
    }

    private suspend fun loadMe(deviceToken: String, lastProfile: String?) {
        token = deviceToken
        try {
            val me = TvShuffleApi(serverUrl, deviceToken).me()
            val last = me.profiles.firstOrNull { it.id == lastProfile && !it.hasPin }
            if (last != null) goHome(me, last) else _screen.value = Screen.ProfilePicker(me)
        } catch (e: ApiException) {
            if (e.status == 401) { store.clearDevice(); startPairing(serverUrl) }
            else _screen.value = Screen.ServerSetup(serverUrl, e.message)
        } catch (e: Exception) {
            _screen.value = Screen.ServerSetup(serverUrl, "Can't reach the TVShuffle server: ${e.message}")
        }
    }

    fun chooseProfile(me: Me, profile: Profile) {
        if (profile.hasPin) { _screen.value = Screen.PinEntry(me, profile); return }
        viewModelScope.launch { store.saveProfile(profile.id); goHome(me, profile) }
    }

    fun submitPin(me: Me, profile: Profile, pin: String) {
        viewModelScope.launch {
            try {
                TvShuffleApi(serverUrl, token).unlock(profile.id, pin)
                goHome(me, profile)
            } catch (e: ApiException) {
                _screen.value = Screen.PinEntry(me, profile, if (e.code == "wrong_pin") "Incorrect PIN" else e.message)
            } catch (e: Exception) {
                _screen.value = Screen.PinEntry(me, profile, "Can't reach the server")
            }
        }
    }

    fun switchProfile(me: Me) { _screen.value = Screen.ProfilePicker(me) }

    fun changeServer() {
        pollJob?.cancel()
        _screen.value = Screen.ServerSetup(serverUrl.ifEmpty { DEFAULT_SERVER })
    }

    companion object {
        const val DEFAULT_SERVER = "http://192.168.1.100:8000"
    }
}
