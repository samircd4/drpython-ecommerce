import React, { useState, useEffect } from 'react';
import toast from 'react-hot-toast';
import { Eye, CheckCircle, XCircle, Star, Trash2, BadgeCheck } from 'lucide-react';
import Breadcrumb from '../components/Layout/Breadcrumb';
import Pagination from '../components/Layout/Pagination';
import FilterBar from '../components/FilterBar/FilterBar';
import ConfirmModal from '../components/Layout/ConfirmModal';
import api from '../api/axiosConfig';
import useProductLink from '../hooks/useProductLink';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../Context/AuthContext';

const PAGE_SIZE = 20; // Backend PageNumberPagination size

const STATUS_TABS = [
    { value: 'pending', label: 'Pending' },
    { value: 'published', label: 'Published' },
    { value: 'hidden', label: 'Hidden' },
    { value: '', label: 'All' },
];

const STATUS_STYLES = {
    published: 'bg-green-500/10 text-green-400 ring-green-500/20',
    pending: 'bg-yellow-500/10 text-yellow-400 ring-yellow-500/20',
    hidden: 'bg-gray-500/10 text-gray-400 ring-gray-500/20',
};

const StatusBadge = ({ status }) => (
    <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ring-1 ${STATUS_STYLES[status] || 'bg-slate-600'}`}>
        {status || 'unknown'}
    </span>
);

const Reviews = () => {
    const navigate = useNavigate();
    const { hasPermission } = useAuth();
    const [searchParams, setSearchParams] = useSearchParams();
    const statusFilter = searchParams.get('status') ?? 'pending';

    const [reviews, setReviews] = useState([]);
    const [loading, setLoading] = useState(true);
    const [totalCount, setTotalCount] = useState(0);
    const [searchQuery, setSearchQuery] = useState('');
    const [debouncedSearch, setDebouncedSearch] = useState('');
    const [rating, setRating] = useState(0);
    const [page, setPage] = useState(1);
    const [sortColumn, setSortColumn] = useState('created_at');
    const [sortDirection, setSortDirection] = useState('desc');
    const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
    const [reviewIdToDelete, setReviewIdToDelete] = useState(null);
    const [isDeleting, setIsDeleting] = useState(false);
    const [refreshKey, setRefreshKey] = useState(0);
    const { copyToClipboard } = useProductLink();

    useEffect(() => {
        const t = setTimeout(() => setDebouncedSearch(searchQuery.trim()), 300);
        return () => clearTimeout(t);
    }, [searchQuery]);

    useEffect(() => {
        const refresh = () => setRefreshKey(k => k + 1);
        window.addEventListener('refreshData', refresh);
        return () => window.removeEventListener('refreshData', refresh);
    }, []);

    useEffect(() => {
        const fetchReviews = async () => {
            setLoading(true);
            try {
                const params = {
                    page,
                    ordering: `${sortDirection === 'desc' ? '-' : ''}${sortColumn}`,
                };
                if (statusFilter) params.status = statusFilter;
                if (debouncedSearch) params.search = debouncedSearch;
                if (rating) params.rating = rating;

                const response = await api.get('/reviews/', { params });
                setReviews(response.data?.results || []);
                setTotalCount(response.data?.count || 0);
            } catch (error) {
                console.error('Failed to fetch reviews:', error);
                toast.error('Failed to load reviews');
            } finally {
                setLoading(false);
            }
        };

        fetchReviews();
    }, [page, statusFilter, debouncedSearch, rating, sortColumn, sortDirection, refreshKey]);

    const changeStatusTab = (value) => {
        setPage(1);
        setSearchParams(value ? { status: value } : { status: '' });
    };

    const handleSort = (column) => {
        const direction = sortColumn === column && sortDirection === 'asc' ? 'desc' : 'asc';
        setSortColumn(column);
        setSortDirection(direction);
        setPage(1);
    };

    const handleModerate = async (reviewId, status) => {
        const label = status === 'published' ? 'approved' : 'hidden';
        try {
            const { data } = await api.post(`/reviews/${reviewId}/moderate/`, { status });
            // Drop it from a status tab it no longer belongs to
            if (statusFilter && statusFilter !== data.status) {
                setReviews(prev => prev.filter(r => r.id !== reviewId));
                setTotalCount(prev => Math.max(0, prev - 1));
            } else {
                setReviews(prev => prev.map(r => (r.id === reviewId ? data : r)));
            }
            toast.success(`Review ${label}`);
        } catch (error) {
            console.error('Failed to moderate review:', error);
            toast.error(error.response?.data?.detail || 'Failed to update review');
        }
    };

    const handleDeleteReview = (reviewId) => {
        setReviewIdToDelete(reviewId);
        setIsDeleteModalOpen(true);
    };

    const handleConfirmDelete = async () => {
        if (!reviewIdToDelete) return;
        setIsDeleting(true);
        try {
            await api.delete(`/reviews/${reviewIdToDelete}/`);
            setReviews(prev => prev.filter(r => r.id !== reviewIdToDelete));
            setTotalCount(prev => Math.max(0, prev - 1));
            toast.success('Review deleted successfully');
            setIsDeleteModalOpen(false);
        } catch (error) {
            console.error('Failed to delete review:', error);
            toast.error('Failed to delete review');
        } finally {
            setIsDeleting(false);
            setReviewIdToDelete(null);
        }
    };

    const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));

    const SortArrow = ({ column }) => {
        if (sortColumn !== column) return <span className="opacity-20 ml-1 inline-flex flex-col leading-[0] align-middle"><span className="text-[8px]">▲</span><span className="text-[8px]">▼</span></span>;
        return <span className="ml-1 inline-flex flex-col leading-[0] align-middle font-bold text-blue-400"><span className={`text-[8px] ${sortDirection === 'asc' ? 'opacity-100' : 'opacity-20'}`}>▲</span><span className={`text-[8px] ${sortDirection === 'desc' ? 'opacity-100' : 'opacity-20'}`}>▼</span></span>;
    };

    const canModerate = hasPermission('reviews.change_review');

    return (
        <div className="p-0 sm:p-6 min-h-screen bg-transparent">
            <Breadcrumb title="Reviews" paths={["Home", "Dashboard", "Reviews"]} />

            <div className="mt-6 flex flex-wrap gap-2">
                {STATUS_TABS.map(tab => (
                    <button
                        key={tab.label}
                        onClick={() => changeStatusTab(tab.value)}
                        className={`px-4 py-2 rounded-xl text-sm font-medium transition-colors cursor-pointer ${
                            statusFilter === tab.value
                                ? 'bg-blue-600 text-white'
                                : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                        }`}
                    >
                        {tab.label}
                    </button>
                ))}
            </div>

            <div className="my-6">
                <FilterBar
                    rating={rating}
                    onRatingChange={(r) => { setRating(r); setPage(1); }}
                    searchQuery={searchQuery}
                    setSearchQuery={(v) => { setSearchQuery(v); setPage(1); }}
                />
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-700 shadow-xl">
                <table className="min-w-full divide-y divide-slate-700">
                    <thead className="text-white bg-[#0b3a61]">
                        <tr>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider">ID</th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider">User</th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider">Product</th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider cursor-pointer" onClick={() => handleSort('rating')}>
                                <div className="flex items-center whitespace-nowrap">Rating <SortArrow column="rating" /></div>
                            </th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider">Comment</th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider cursor-pointer" onClick={() => handleSort('status')}>
                                <div className="flex items-center whitespace-nowrap">Status <SortArrow column="status" /></div>
                            </th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider cursor-pointer" onClick={() => handleSort('created_at')}>
                                <div className="flex items-center whitespace-nowrap">Date <SortArrow column="created_at" /></div>
                            </th>
                            <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="bg-transparent divide-y divide-slate-700">
                        {loading ? (
                            <tr><td colSpan="8" className="text-center py-8 text-slate-400">Loading reviews...</td></tr>
                        ) : reviews.length === 0 ? (
                            <tr><td colSpan="8" className="text-center py-8 text-slate-400">No reviews found.</td></tr>
                        ) : reviews.map(r => (
                            <tr
                                key={r.id}
                                onClick={() => navigate(`/products/view/${r.product}`)}
                                className="hover:bg-slate-800 transition-colors cursor-pointer"
                            >
                                <td className="px-6 py-4 whitespace-nowrap text-slate-400 text-xs font-mono">{r.id}</td>
                                <td className="px-6 py-4 whitespace-nowrap">
                                    <div className="flex items-center gap-3">
                                        <img src={r.customer_avatar || `https://ui-avatars.com/api/?name=${encodeURIComponent(r.customer_name || 'U')}&background=random`} alt={r.customer_name} className="w-8 h-8 rounded-lg object-cover" />
                                        <div className="flex flex-col">
                                            <span className="text-slate-100 font-medium text-sm">{r.customer_name || 'Anonymous'}</span>
                                            {r.is_verified && (
                                                <span className="flex items-center gap-1 text-[10px] text-emerald-400 font-semibold">
                                                    <BadgeCheck className="w-3 h-3" /> Verified purchase
                                                </span>
                                            )}
                                        </div>
                                    </div>
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap text-slate-300 text-sm">
                                    <span
                                        onClick={(e) => { e.stopPropagation(); copyToClipboard(r.product_slug, r.product_name); }}
                                        className="cursor-pointer hover:text-blue-400 transition-colors"
                                        title="Click to copy product link"
                                    >
                                        {r.product_name || `Product ID: ${r.product}`}
                                    </span>
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap">
                                    <div className="flex items-center gap-1 text-yellow-500">
                                        <Star className="w-3 h-3 fill-current" />
                                        <span className="text-xs font-bold">{r.rating}</span>
                                    </div>
                                </td>
                                <td className="px-6 py-4 max-w-xs">
                                    <p className="text-slate-400 text-sm truncate" title={r.comment}>{r.comment}</p>
                                    {(r.images?.length > 0 || r.image) && (
                                        <div className="flex gap-1 mt-1">
                                            {[r.image, ...(r.images || []).map(i => i.image)].filter(Boolean).slice(0, 4).map((src, i) => (
                                                <a key={i} href={src} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>
                                                    <img src={src} alt="" className="w-8 h-8 rounded-lg object-cover border border-slate-700" />
                                                </a>
                                            ))}
                                        </div>
                                    )}
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap"><StatusBadge status={r.status} /></td>
                                <td className="px-6 py-4 whitespace-nowrap text-slate-500 text-xs">
                                    {new Date(r.created_at).toLocaleDateString()}
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                                    <div className="flex space-x-2">
                                        {hasPermission('reviews.view_review') && (
                                            <button
                                                onClick={() => navigate(`/products/view/${r.product}`)}
                                                title="View"
                                                className="p-1.5 bg-blue-500/10 text-blue-400 rounded-lg hover:bg-blue-500 hover:text-white transition-all cursor-pointer"
                                            >
                                                <Eye className="h-4 w-4" />
                                            </button>
                                        )}
                                        {canModerate && r.status !== 'published' && (
                                            <button title="Approve" onClick={() => handleModerate(r.id, 'published')} className="p-1.5 bg-green-500/10 text-green-400 rounded-lg hover:bg-green-500 hover:text-white transition-all cursor-pointer"><CheckCircle className="h-4 w-4" /></button>
                                        )}
                                        {canModerate && r.status !== 'hidden' && (
                                            <button title="Hide" onClick={() => handleModerate(r.id, 'hidden')} className="p-1.5 bg-amber-500/10 text-amber-400 rounded-lg hover:bg-amber-500 hover:text-white transition-all cursor-pointer"><XCircle className="h-4 w-4" /></button>
                                        )}
                                        {hasPermission('reviews.delete_review') && (
                                            <button title="Delete" onClick={() => handleDeleteReview(r.id)} className="p-1.5 bg-red-500/10 text-red-400 rounded-lg hover:bg-red-500 hover:text-white transition-all cursor-pointer"><Trash2 className="h-4 w-4" /></button>
                                        )}
                                    </div>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4">
                <div className="text-sm text-slate-400">showing <span className="text-slate-200 font-semibold">{reviews.length}</span> of <span className="text-slate-200 font-semibold">{totalCount}</span> results</div>
                <Pagination page={page} setPage={setPage} total={totalPages} />
            </div>

            <ConfirmModal
                isOpen={isDeleteModalOpen}
                isLoading={isDeleting}
                onClose={() => setIsDeleteModalOpen(false)}
                onConfirm={handleConfirmDelete}
                title="Are You Sure!"
                message="Want to delete this review?"
            />
        </div>
    );
};

export default Reviews;
