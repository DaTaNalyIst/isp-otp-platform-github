// Auth Response Models

class LoginInitiateResponse {
  final String otpRequestId;
  final String channel;
  final String destination;
  final int expiresInSeconds;
  final int maxAttempts;
  final String message;

  const LoginInitiateResponse({
    required this.otpRequestId,
    required this.channel,
    required this.destination,
    required this.expiresInSeconds,
    required this.maxAttempts,
    required this.message,
  });

  factory LoginInitiateResponse.fromJson(Map<String, dynamic> json) {
    return LoginInitiateResponse(
      otpRequestId: json['otp_request_id'] as String,
      channel: json['channel'] as String,
      destination: json['destination'] as String,
      expiresInSeconds: json['expires_in_seconds'] as int,
      maxAttempts: json['max_attempts'] as int,
      message: json['message'] as String? ?? '',
    );
  }
}

class TokenResponse {
  final String accessToken;
  final String refreshToken;
  final String tokenType;
  final int expiresIn;
  final String userId;
  final String role;

  const TokenResponse({
    required this.accessToken,
    required this.refreshToken,
    required this.tokenType,
    required this.expiresIn,
    required this.userId,
    required this.role,
  });

  factory TokenResponse.fromJson(Map<String, dynamic> json) {
    return TokenResponse(
      accessToken: json['access_token'] as String,
      refreshToken: json['refresh_token'] as String,
      tokenType: json['token_type'] as String? ?? 'Bearer',
      expiresIn: json['expires_in'] as int,
      userId: json['user_id'] as String,
      role: json['role'] as String,
    );
  }
}
