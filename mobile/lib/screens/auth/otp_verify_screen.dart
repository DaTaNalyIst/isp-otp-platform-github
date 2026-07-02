// ──────────────────────────────────────────────────────────────
// OTP Verify Screen — animated PIN entry with countdown timer
// ──────────────────────────────────────────────────────────────

import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:pinput/pinput.dart';

import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/app_button.dart';

class OTPVerifyScreen extends ConsumerStatefulWidget {
  final String otpRequestId;
  final String destination;
  final String channel;

  const OTPVerifyScreen({
    super.key,
    required this.otpRequestId,
    required this.destination,
    required this.channel,
  });

  @override
  ConsumerState<OTPVerifyScreen> createState() => _OTPVerifyScreenState();
}

class _OTPVerifyScreenState extends ConsumerState<OTPVerifyScreen>
    with TickerProviderStateMixin {
  final _pinController = TextEditingController();
  final _pinFocus = FocusNode();

  static const _otpLength = 6;
  static const _cooldown = 60;

  bool _isVerifying = false;
  bool _isResending = false;
  int _countdown = _cooldown;
  Timer? _timer;
  String? _error;

  // Shake animation for wrong OTP
  late AnimationController _shakeCtrl;
  late Animation<double> _shakeAnim;

  @override
  void initState() {
    super.initState();
    _shakeCtrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 500));
    _shakeAnim = Tween<double>(begin: 0, end: 12).animate(
      CurvedAnimation(parent: _shakeCtrl, curve: Curves.elasticIn),
    );
    _startCountdown();
    WidgetsBinding.instance.addPostFrameCallback((_) => _pinFocus.requestFocus());
  }

  @override
  void dispose() {
    _pinController.dispose();
    _pinFocus.dispose();
    _timer?.cancel();
    _shakeCtrl.dispose();
    super.dispose();
  }

  void _startCountdown() {
    _timer?.cancel();
    setState(() => _countdown = _cooldown);
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (_countdown <= 0) { t.cancel(); return; }
      if (mounted) setState(() => _countdown--);
    });
  }

  Future<void> _verify(String code) async {
    if (code.length != _otpLength || _isVerifying) return;
    setState(() { _isVerifying = true; _error = null; });

    final authState = ref.read(authNotifierProvider);

    try {
      await ref.read(authNotifierProvider.notifier).completeLogin(
        otpCode: code,
        userId: authState.pendingUserId ?? '',
      );
      if (!mounted) return;
      // Router will redirect to /home via auth guard
    } catch (e) {
      if (!mounted) return;
      _pinController.clear();
      setState(() {
        _error = _parseError(e.toString());
        _isVerifying = false;
      });
      _shakeCtrl.forward(from: 0);
      HapticFeedback.heavyImpact();
    }
  }

  Future<void> _resend() async {
    if (_countdown > 0 || _isResending) return;
    setState(() { _isResending = true; _error = null; });
    try {
      await ApiService().resendOTP(widget.otpRequestId);
      _startCountdown();
      _pinController.clear();
      _pinFocus.requestFocus();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('OTP resent!'), backgroundColor: Colors.green),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Failed to resend OTP. Please try again.');
    } finally {
      if (mounted) setState(() => _isResending = false);
    }
  }

  String _parseError(String e) {
    if (e.contains('OTP_EXPIRED'))      return 'Your OTP has expired. Please request a new one.';
    if (e.contains('OTP_MAX_ATTEMPTS')) return 'Too many attempts. Please start over.';
    if (e.contains('OTP_INVALID'))      return 'Invalid OTP. Please check and try again.';
    return 'Verification failed. Please try again.';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final channelIcon = widget.channel == 'sms' ? '📱' : '✉️';
    final channelLabel = widget.channel == 'sms' ? 'SMS' : 'Email';

    final defaultPinTheme = PinTheme(
      width: 52,
      height: 60,
      textStyle: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
      decoration: BoxDecoration(
        color: theme.inputDecorationTheme.fillColor,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: theme.dividerColor),
      ),
    );

    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () => context.pop(),
        ),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              const SizedBox(height: 16),

              // Icon
              Container(
                width: 72,
                height: 72,
                decoration: BoxDecoration(
                  color: AppTheme.accent.withOpacity(0.1),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(channelIcon, style: const TextStyle(fontSize: 36),
                  textAlign: TextAlign.center),
              ),
              const SizedBox(height: 24),

              Text('Enter OTP', style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              Text(
                'We sent a 6-digit code via $channelLabel to\n${widget.destination}',
                style: theme.textTheme.bodyMedium?.copyWith(color: Colors.grey),
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 40),

              // PIN Input with shake animation
              AnimatedBuilder(
                animation: _shakeAnim,
                builder: (context, child) {
                  return Transform.translate(
                    offset: Offset(_shakeAnim.value * ((_shakeCtrl.value < 0.5) ? 1 : -1), 0),
                    child: child,
                  );
                },
                child: Pinput(
                  controller: _pinController,
                  focusNode: _pinFocus,
                  length: _otpLength,
                  defaultPinTheme: defaultPinTheme,
                  focusedPinTheme: defaultPinTheme.copyWith(
                    decoration: defaultPinTheme.decoration!.copyWith(
                      border: Border.all(color: AppTheme.accent, width: 2),
                    ),
                  ),
                  submittedPinTheme: defaultPinTheme.copyWith(
                    decoration: defaultPinTheme.decoration!.copyWith(
                      color: AppTheme.accent.withOpacity(0.1),
                      border: Border.all(color: AppTheme.accent),
                    ),
                  ),
                  errorPinTheme: defaultPinTheme.copyWith(
                    decoration: defaultPinTheme.decoration!.copyWith(
                      border: Border.all(color: AppTheme.danger, width: 2),
                    ),
                  ),
                  onCompleted: _verify,
                  keyboardType: TextInputType.number,
                  hapticFeedbackType: HapticFeedbackType.lightImpact,
                ),
              ),
              const SizedBox(height: 16),

              // Error message
              if (_error != null)
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.danger.withOpacity(0.1),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppTheme.danger.withOpacity(0.3)),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.error_outline, color: AppTheme.danger, size: 18),
                      const SizedBox(width: 8),
                      Expanded(child: Text(_error!, style: TextStyle(color: AppTheme.danger, fontSize: 13))),
                    ],
                  ),
                ),

              const SizedBox(height: 32),

              // Verify button
              AppButton(
                label: 'Verify',
                isLoading: _isVerifying,
                onPressed: _isVerifying ? null : () => _verify(_pinController.text),
              ),

              const SizedBox(height: 24),

              // Countdown / Resend
              _countdown > 0
                  ? RichText(
                      textAlign: TextAlign.center,
                      text: TextSpan(
                        style: theme.textTheme.bodyMedium?.copyWith(color: Colors.grey),
                        children: [
                          const TextSpan(text: 'Resend available in '),
                          TextSpan(
                            text: '${_countdown}s',
                            style: TextStyle(fontWeight: FontWeight.bold, color: theme.colorScheme.primary),
                          ),
                        ],
                      ),
                    )
                  : TextButton(
                      onPressed: _isResending ? null : _resend,
                      child: _isResending
                          ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Text('Resend OTP'),
                    ),
            ],
          ),
        ),
      ),
    );
  }
}
