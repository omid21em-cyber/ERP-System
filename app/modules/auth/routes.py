from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.services import (
    authenticate_user,
    perform_logout,
    is_captcha_required,
    generate_captcha_challenge,
)
from app.modules.core.services import log_audit

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("core.dashboard"))

    username_val = ""
    if request.method == "POST":
        username_val = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        captcha_input = request.form.get("captcha_input", "")

        ok, msg = authenticate_user(username_val, password, captcha_input)
        if ok:
            if current_user.must_change_password:
                flash("لطفاً پیش از ادامه کار، رمز عبور جدید خود را تنظیم کنید.", "warning")
                return redirect(url_for("auth.change_password"))
            flash(msg, "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("core.dashboard"))
        else:
            flash(msg, "danger")

    show_captcha = is_captcha_required(username_val)
    captcha_question = generate_captcha_challenge() if show_captcha else None
    return render_template(
        "auth/login.html",
        username=username_val,
        show_captcha=show_captcha,
        captcha_question=captcha_question,
    )


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    perform_logout(current_user, reason="manual_logout")
    flash("شما با موفقیت از سامانه خارج شدید.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_pw = request.form.get("current_password", "")
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")

        if not current_user.check_password(current_pw):
            flash("رمز عبور فعلی صحیح نیست.", "danger")
        elif len(new_pw) < 8:
            flash("رمز عبور جدید باید حداقل ۸ کاراکتر باشد.", "danger")
        elif new_pw == current_pw:
            flash("رمز عبور جدید نباید با رمز عبور فعلی یکسان باشد.", "danger")
        elif new_pw != confirm_pw:
            flash("تکرار رمز عبور جدید مطابقت ندارد.", "danger")
        else:
            current_user.set_password(new_pw)
            current_user.must_change_password = False
            db.session.commit()
            log_audit(
                "auth",
                "PASSWORD_CHANGED",
                "تغییر رمز عبور توسط کاربر",
                entity_type="User",
                entity_id=current_user.id,
            )
            flash("رمز عبور با موفقیت تغییر یافت.", "success")
            return redirect(url_for("core.dashboard"))

    return render_template("auth/change_password.html", mandatory=current_user.must_change_password)
