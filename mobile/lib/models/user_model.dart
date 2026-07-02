// ──────────────────────────────────────────────────────────────
// Data Models
// ──────────────────────────────────────────────────────────────

// ── User Model ───────────────────────────────────────────────

class UserModel {
  final String id;
  final String email;
  final String? phone;
  final String firstName;
  final String lastName;
  final String status;
  final String? role;
  final bool emailVerified;
  final bool phoneVerified;
  final String? customerId;
  final String? servicePlan;
  final String createdAt;
  final String? lastLoginAt;

  const UserModel({
    required this.id,
    required this.email,
    this.phone,
    required this.firstName,
    required this.lastName,
    required this.status,
    this.role,
    required this.emailVerified,
    required this.phoneVerified,
    this.customerId,
    this.servicePlan,
    required this.createdAt,
    this.lastLoginAt,
  });

  factory UserModel.fromJson(Map<String, dynamic> json) {
    return UserModel(
      id: json['id'] as String,
      email: json['email'] as String,
      phone: json['phone'] as String?,
      firstName: json['first_name'] as String,
      lastName: json['last_name'] as String,
      status: json['status'] as String,
      role: json['role'] as String?,
      emailVerified: json['email_verified'] as bool? ?? false,
      phoneVerified: json['phone_verified'] as bool? ?? false,
      customerId: json['customer_id'] as String?,
      servicePlan: json['service_plan'] as String?,
      createdAt: json['created_at'] as String,
      lastLoginAt: json['last_login_at'] as String?,
    );
  }

  String get fullName => '$firstName $lastName';
  String get initials => '${firstName.isNotEmpty ? firstName[0] : ""}${lastName.isNotEmpty ? lastName[0] : ""}';
  bool get isAdmin => role == 'admin' || role == 'super_admin';
  bool get isTechnician => role == 'technician';
}
