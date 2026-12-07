from django.contrib import admin

from .models import BoardTask, ChatMessage, Comment, Favorite, MentorReview, Project, ProjectMember, ProjectUpdate, Tag, TeamRole, Vote

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "status", "stage", "created_at")
    search_fields = ("title", "description")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("author", "project", "created_at")
    search_fields = ("text",)


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ("user", "project", "created_at")


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "project", "created_at")
    search_fields = ("user__username", "project__title")

@admin.register(ProjectMember)
class ProjectMemberAdmin(admin.ModelAdmin):
    list_display = ('user', 'project', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(TeamRole)
class TeamRoleAdmin(admin.ModelAdmin):
    list_display = ('name', 'project', 'can_write', 'can_delete_messages', 'can_pin', 'is_default')


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ('project', 'author', 'created_at', 'deleted_at')
    list_filter = ('project',)


@admin.register(ProjectUpdate)
class ProjectUpdateAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "author", "created_at")
    search_fields = ("title", "body")


@admin.register(MentorReview)
class MentorReviewAdmin(admin.ModelAdmin):
    list_display = ("project", "author", "summary", "updated_at")
    search_fields = ("summary", "strengths", "recommendations")


@admin.register(BoardTask)
class BoardTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "column", "priority", "assignee", "updated_at")
    list_filter = ("column", "priority")
    search_fields = ("title", "details")