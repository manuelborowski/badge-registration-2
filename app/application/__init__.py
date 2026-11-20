__all__ = ["user", "socketio", "datatables", "common", "settings", "cron", "models", "email", "student", "staff", "registration", "sdh_updates", "cron_table"]

import app.application.user
import app.application.socketio
import app.application.datatables
import app.application.common
import app.application.settings
import app.application.models
import app.application.email
import app.application.staff
import app.application.student
import app.application.registration
import app.application.sdh_updates

from app.application.student import cron_student_load_from_sdh
from app.application.staff import cron_staff_load_from_sdh
from app.application.sdh_updates import cron_renew_subscription
# tag, cront-task, label, help
cron_table = [
   ('SDH-UPDATE-SUBSCRIBE', cron_renew_subscription, 'NAAR SDH, vernieuw abonnement op wijzigingen', ''),
   ('SDH-STUDENT-UPLOAD', cron_student_load_from_sdh, 'VAN SDH, upload studenten', ''),
   ('SDH-STAFF-UPLOAD', cron_staff_load_from_sdh, 'VAN SDH, upload personeel', ''),
]

import app.application.cron
