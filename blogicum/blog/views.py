from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post

User = get_user_model()
POSTS_PER_PAGE = 10


def filter_published(queryset):
    return queryset.filter(
        is_published=True,
        category__is_published=True,
        pub_date__lte=timezone.now(),
    )


def with_comment_count(queryset):
    return queryset.annotate(
        comment_count=Count('comments'),
    ).order_by(*Post._meta.ordering)


def posts(queryset, *, published_only=True):
    queryset = queryset.select_related('author', 'category', 'location')
    if published_only:
        queryset = filter_published(queryset)
    return with_comment_count(queryset)


def visible_post(request, post_id):
    visible = Q(
        pk__in=filter_published(Post.objects.all()).values('pk'),
    )
    if request.user.is_authenticated:
        visible |= Q(author=request.user)
    return get_object_or_404(
        posts(Post.objects.all(), published_only=False).filter(visible),
        pk=post_id,
    )


def page(request, queryset):
    paginator = Paginator(queryset, POSTS_PER_PAGE)
    return paginator.get_page(request.GET.get('page'))


def index(request):
    page_obj = page(request, posts(Post.objects.all()))
    return render(request, 'blog/index.html', {'page_obj': page_obj})


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True,
    )
    queryset = posts(category.post_set.all())
    return render(request, 'blog/category.html', {
        'category': category, 'page_obj': page(request, queryset),
    })


def profile(request, username):
    author = get_object_or_404(User, username=username)
    queryset = posts(
        author.post_set.all(), published_only=request.user != author,
    )
    return render(request, 'blog/profile.html', {
        'profile': author, 'page_obj': page(request, queryset),
    })


@login_required
def edit_profile(request):
    form = ProfileForm(
        request.POST if request.method == 'POST' else None,
        instance=request.user,
    )
    if form.is_valid():
        user = form.save()
        return redirect('blog:profile', username=user.username)
    return render(request, 'blog/user.html', {'form': form})


def render_post(request, post, form):
    return render(request, 'blog/detail.html', {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
    })


def post_detail(request, post_id):
    queryset = Post.objects.select_related('author', 'category', 'location')
    post = get_object_or_404(queryset, pk=post_id)
    if post.author_id != request.user.pk:
        post = get_object_or_404(filter_published(queryset), pk=post_id)
    return render_post(request, post, CommentForm())


@login_required
def create_post(request):
    form = PostForm(
        request.POST or None, request.FILES or None,
    )
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    post = visible_post(request, post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post.pk)
    form = PostForm(
        request.POST or None, request.FILES or None,
        instance=post,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post.pk)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id, author=request.user)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    form = PostForm(instance=post)
    return render(request, 'blog/create.html', {'form': form})


@login_required
@require_POST
def add_comment(request, post_id):
    post = visible_post(request, post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
        return redirect('blog:post_detail', post_id=post.pk)
    return render_post(request, post, form)


@login_required
def edit_comment(request, post_id, comment_id):
    post = visible_post(request, post_id)
    comment = get_object_or_404(Comment, pk=comment_id, post=post)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post.pk)
    form = CommentForm(
        request.POST if request.method == 'POST' else None, instance=comment,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post.pk)
    context = {'form': form, 'comment': comment}
    return render(request, 'blog/comment.html', context)


@login_required
def delete_comment(request, post_id, comment_id):
    post = visible_post(request, post_id)
    comment = get_object_or_404(
        Comment, pk=comment_id, post=post, author=request.user,
    )
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post.pk)
    return render(request, 'blog/comment.html', {'comment': comment})
