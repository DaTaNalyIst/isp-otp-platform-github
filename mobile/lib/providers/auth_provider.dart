// ──────────────────────────────────────────────────────────────
// Auth Provider — Riverpod state management for authentication
// ──────────────────────────────────────────────────────────────

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../models/user_model.dart';
import '../models/auth_model.dart';
import '../services/api_service.dart';

// ── Auth State ───────────────────────────────────────────────

class AuthState {
  final bool isAuthenticated;
  final bool isLoading;
  final UserModel? user;
  final String? accessToken;
  final String? refreshToken;
  final String? error;

  // Pending OTP verification
  final String? pendingOtpRequestId;
  final String? pendingDestination;
  final String? pendingChannel;
  final String? pendingUserId;

  const AuthState({
    this.isAuthenticated = false,
    this.isLoading = false,
    this.user,
    this.accessToken,
    this.refreshToken,
    this.error,
    this.pendingOtpRequestId,
    this.pendingDestination,
    this.pendingChannel,
    this.pendingUserId,
  });

  AuthState copyWith({
    bool? isAuthenticated,
    bool? isLoading,
    UserModel? user,
    String? accessToken,
    String? refreshToken,
    String? error,
    String? pendingOtpRequestId,
    String? pendingDestination,
    String? pendingChannel,
    String? pendingUserId,
  }) {
    return AuthState(
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      isLoading: isLoading ?? this.isLoading,
      user: user ?? this.user,
      accessToken: accessToken ?? this.accessToken,
      refreshToken: refreshToken ?? this.refreshToken,
      error: error,
      pendingOtpRequestId: pendingOtpRequestId ?? this.pendingOtpRequestId,
      pendingDestination: pendingDestination ?? this.pendingDestination,
      pendingChannel: pendingChannel ?? this.pendingChannel,
      pendingUserId: pendingUserId ?? this.pendingUserId,
    );
  }
}

// ── Auth Notifier ────────────────────────────────────────────

class AuthNotifier extends StateNotifier<AuthState> {
  final ApiService _api;
  final FlutterSecureStorage _storage;

  static const _accessTokenKey  = 'access_token';
  static const _refreshTokenKey = 'refresh_token';

  AuthNotifier(this._api, this._storage) : super(const AuthState()) {
    _loadStoredTokens();
  }

  Future<void> _loadStoredTokens() async {
    final refresh = await _storage.read(key: _refreshTokenKey);
    if (refresh != null) {
      try {
        final tokens = await _api.refreshTokens(refresh);
        await _persistTokens(tokens.accessToken, tokens.refreshToken);
        final user = await _api.getMe(tokens.accessToken);
        state = state.copyWith(
          isAuthenticated: true,
          accessToken: tokens.accessToken,
          refreshToken: tokens.refreshToken,
          user: user,
        );
      } catch (_) {
        await _clearTokens();
      }
    }
  }

  Future<LoginInitiateResponse> initiateLogin({
    required String identifier,
    required String password,
    required String channel,
  }) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final response = await _api.initiateLogin(
        identifier: identifier,
        password: password,
        channel: channel,
      );
      state = state.copyWith(
        isLoading: false,
        pendingOtpRequestId: response.otpRequestId,
        pendingDestination: response.destination,
        pendingChannel: response.channel,
      );
      return response;
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
      rethrow;
    }
  }

  Future<void> completeLogin({
    required String otpCode,
    required String userId,
  }) async {
    if (state.pendingOtpRequestId == null) throw Exception('No pending OTP');
    state = state.copyWith(isLoading: true, error: null);
    try {
      final tokens = await _api.verifyLogin(
        otpRequestId: state.pendingOtpRequestId!,
        otpCode: otpCode,
        userId: userId,
      );
      await _persistTokens(tokens.accessToken, tokens.refreshToken);
      final user = await _api.getMe(tokens.accessToken);
      state = state.copyWith(
        isAuthenticated: true,
        isLoading: false,
        accessToken: tokens.accessToken,
        refreshToken: tokens.refreshToken,
        user: user,
        pendingOtpRequestId: null,
        pendingDestination: null,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
      rethrow;
    }
  }

  Future<void> logout() async {
    state = state.copyWith(isLoading: true);
    try {
      if (state.accessToken != null) {
        await _api.logout(accessToken: state.accessToken!);
      }
    } catch (_) {} finally {
      await _clearTokens();
      state = const AuthState();
    }
  }

  Future<void> refreshUser() async {
    if (state.accessToken == null) return;
    try {
      final user = await _api.getMe(state.accessToken!);
      state = state.copyWith(user: user);
    } catch (_) {}
  }

  Future<void> _persistTokens(String access, String refresh) async {
    await _storage.write(key: _accessTokenKey, value: access);
    await _storage.write(key: _refreshTokenKey, value: refresh);
  }

  Future<void> _clearTokens() async {
    await _storage.delete(key: _accessTokenKey);
    await _storage.delete(key: _refreshTokenKey);
  }
}

// ── Providers ────────────────────────────────────────────────

final secureStorageProvider = Provider<FlutterSecureStorage>((ref) {
  return const FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
    iOptions: IOSOptions(
      accessibility: KeychainAccessibility.first_unlock_this_device,
    ),
  );
});

final apiServiceProvider = Provider<ApiService>((ref) => ApiService());

final authNotifierProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  return AuthNotifier(
    ref.watch(apiServiceProvider),
    ref.watch(secureStorageProvider),
  );
});

// Convenience alias
final authStateProvider = authNotifierProvider;
