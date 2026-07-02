// ──────────────────────────────────────────────────────────────
// API Service — Dio HTTP client with interceptors
// ──────────────────────────────────────────────────────────────

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../models/user_model.dart';
import '../models/auth_model.dart';

const String _baseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'https://portal.yourdomain.com/api/v1',
);

class ApiService {
  late final Dio _dio;
  late final Dio _authDio; // separate instance for refresh (avoids interceptor loop)
  final _storage = const FlutterSecureStorage();

  ApiService() {
    _dio = _createDio();
    _authDio = _createDio(withInterceptors: false);
    _dio.interceptors.add(_AuthInterceptor(_storage, _authDio));
  }

  Dio _createDio({bool withInterceptors = true}) {
    final dio = Dio(BaseOptions(
      baseUrl: _baseUrl,
      connectTimeout: const Duration(seconds: 10),
      receiveTimeout: const Duration(seconds: 30),
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
    ));

    if (withInterceptors) {
      dio.interceptors.add(LogInterceptor(
        requestBody: false,
        responseBody: false,
        logPrint: (log) => debugPrint('[API] $log'),
      ));
    }
    return dio;
  }

  // ── Auth ─────────────────────────────────────────────────────

  Future<LoginInitiateResponse> initiateLogin({
    required String identifier,
    required String password,
    required String channel,
  }) async {
    final resp = await _dio.post('/auth/login/initiate', data: {
      'identifier': identifier,
      'password': password,
      'channel': channel,
    });
    return LoginInitiateResponse.fromJson(resp.data);
  }

  Future<TokenResponse> verifyLogin({
    required String otpRequestId,
    required String otpCode,
    required String userId,
  }) async {
    final resp = await _dio.post('/auth/login/verify', data: {
      'otp_request_id': otpRequestId,
      'otp_code': otpCode,
      'user_id': userId,
    });
    return TokenResponse.fromJson(resp.data);
  }

  Future<TokenResponse> refreshTokens(String refreshToken) async {
    final resp = await _authDio.post('/auth/refresh', data: {
      'refresh_token': refreshToken,
    });
    return TokenResponse.fromJson(resp.data);
  }

  Future<void> logout({required String accessToken}) async {
    try {
      await _dio.post('/auth/logout',
        data: {'jti': _extractJti(accessToken)},
        options: Options(headers: {'Authorization': 'Bearer $accessToken'}),
      );
    } catch (_) {}
  }

  // ── User ─────────────────────────────────────────────────────

  Future<UserModel> getMe(String accessToken) async {
    final resp = await _dio.get('/users/me',
      options: Options(headers: {'Authorization': 'Bearer $accessToken'}),
    );
    return UserModel.fromJson(resp.data);
  }

  Future<UserModel> updateMe(Map<String, dynamic> data) async {
    final resp = await _dio.patch('/users/me', data: data);
    return UserModel.fromJson(resp.data);
  }

  // ── OTP ──────────────────────────────────────────────────────

  Future<Map<String, dynamic>> generateOTP({
    required String channel,
    required String purpose,
  }) async {
    final resp = await _dio.post('/otp/generate', data: {
      'channel': channel,
      'purpose': purpose,
      'otp_type': 'numeric_6',
    });
    return resp.data;
  }

  Future<Map<String, dynamic>> verifyOTP({
    required String otpRequestId,
    required String otpCode,
  }) async {
    final resp = await _dio.post('/otp/verify', data: {
      'otp_request_id': otpRequestId,
      'otp_code': otpCode,
    });
    return resp.data;
  }

  Future<Map<String, dynamic>> resendOTP(String otpRequestId) async {
    final resp = await _dio.post('/otp/resend', data: {'otp_request_id': otpRequestId});
    return resp.data;
  }

  // ── Sessions ─────────────────────────────────────────────────

  Future<List<dynamic>> getSessions() async {
    final resp = await _dio.get('/sessions/');
    return resp.data['sessions'] as List;
  }

  Future<void> revokeSession(String sessionId) async {
    await _dio.delete('/sessions/$sessionId');
  }

  // ── Devices ──────────────────────────────────────────────────

  Future<List<dynamic>> getDevices() async {
    final resp = await _dio.get('/devices/');
    return resp.data['devices'] as List;
  }

  Future<Map<String, dynamic>> registerDevice(Map<String, dynamic> deviceData) async {
    final resp = await _dio.post('/devices/register', data: deviceData);
    return resp.data;
  }

  // ── Notifications ─────────────────────────────────────────────

  Future<Map<String, dynamic>> getNotifications({int page = 1, bool unreadOnly = false}) async {
    final resp = await _dio.get('/notifications/', queryParameters: {
      'page': page,
      'unread_only': unreadOnly,
    });
    return resp.data;
  }

  Future<void> markNotificationRead(String notificationId) async {
    await _dio.post('/notifications/$notificationId/read');
  }

  // ── Helper ───────────────────────────────────────────────────

  String _extractJti(String token) {
    try {
      final parts = token.split('.');
      if (parts.length != 3) return '';
      final payload = parts[1];
      final padded = payload.padRight(payload.length + (4 - payload.length % 4) % 4, '=');
      final decoded = String.fromCharCodes(base64Url.decode(padded));
      final json = jsonDecode(decoded) as Map<String, dynamic>;
      return json['jti'] ?? '';
    } catch (_) {
      return '';
    }
  }
}

// ── Auth Interceptor ─────────────────────────────────────────

class _AuthInterceptor extends QueuedInterceptor {
  final FlutterSecureStorage _storage;
  final Dio _refreshDio;
  static const _accessKey  = 'access_token';
  static const _refreshKey = 'refresh_token';

  _AuthInterceptor(this._storage, this._refreshDio);

  @override
  Future<void> onRequest(RequestOptions options, RequestInterceptorHandler handler) async {
    final token = await _storage.read(key: _accessKey);
    if (token != null) {
      options.headers['Authorization'] = 'Bearer $token';
    }
    handler.next(options);
  }

  @override
  Future<void> onError(DioException err, ErrorInterceptorHandler handler) async {
    if (err.response?.statusCode == 401) {
      final refreshToken = await _storage.read(key: _refreshKey);
      if (refreshToken != null) {
        try {
          final resp = await _refreshDio.post('/auth/refresh', data: {'refresh_token': refreshToken});
          final newAccess = resp.data['access_token'] as String;
          final newRefresh = resp.data['refresh_token'] as String;
          await _storage.write(key: _accessKey, value: newAccess);
          await _storage.write(key: _refreshKey, value: newRefresh);

          // Retry original request
          err.requestOptions.headers['Authorization'] = 'Bearer $newAccess';
          final retried = await _refreshDio.fetch(err.requestOptions);
          handler.resolve(retried);
          return;
        } catch (_) {
          await _storage.deleteAll();
        }
      }
    }
    handler.next(err);
  }
}

// ignore: depend_on_referenced_packages
import 'dart:convert';
void debugPrint(String msg) {}
